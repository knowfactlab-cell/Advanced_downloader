"""xHamster extractor fallback: mirror normalization, embed player fallback,
direct curl_cffi scraping (window.initials HLS + MP4 + preload scan),
proxy/cookie support, and optional `unofficial-api-for-xhamster` fallback.
"""
from __future__ import annotations

import asyncio
import http.cookiejar
import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

log = logging.getLogger(__name__)

HOST_RE = re.compile(
    r"https?://(?:[^/]*\.)?(?:xhamster\d*\.[a-z0-9.-]+|xh(?:ms|day|vid|access|open|website|channel)\d*\.[a-z0-9.-]+)",
    re.I,
)
HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240)
_QUALITY_RE = re.compile(r"(\d{3,4})")
_VIDEO_ID_RE = re.compile(r"(?:/embed/|-)([A-Za-z0-9]{6,16})(?:[/?#]|$)")
_M3U8_RE = re.compile(r"https?:\\?/\\?/[^\s\"'<>\\]+\.m3u8[^\s\"'<>\\]*", re.I)
_MP4_RE = re.compile(r"https?:\\?/\\?/[^\s\"'<>\\]+?(\d{3,4})p[^\s\"'<>\\]*\.mp4[^\s\"'<>\\]*", re.I)
_client = None


def matches(url: str) -> bool:
    return bool(HOST_RE.match(url or ""))


def canonical_url(url: str) -> str:
    """Normalize regional/mobile xHamster mirrors (e.g. xhamster46.desi) to https://xhamster.com."""
    sp = urlsplit(url)
    return urlunsplit(("https", "xhamster.com", sp.path, sp.query, ""))


def extract_video_id(url: str) -> str | None:
    m = _VIDEO_ID_RE.search(urlsplit(url).path)
    return m.group(1) if m else None


def _candidate_urls(url: str) -> list[str]:
    """Build prioritized candidate URLs: canonical watch, embed player, original watch, original embed."""
    out: list[str] = []
    sp = urlsplit(url)
    vid = extract_video_id(url)
    for u in (
        canonical_url(url),
        f"https://xhamster.com/embed/{vid}" if vid else None,
        url,
        f"{sp.scheme}://{sp.netloc}/embed/{vid}" if vid and sp.netloc else None,
    ):
        if u and u not in out:
            out.append(u)
    return out


def _load_cookies(cookies_file: str | None) -> dict[str, str]:
    # Default soft-consent cookies (user cookies override these if present)
    cookies: dict[str, str] = {
        "age_verified": "1",
        "cookie_accept": "1",
        "parental_control": "0",
    }
    if not cookies_file or not Path(cookies_file).is_file():
        return cookies
    jar = http.cookiejar.MozillaCookieJar()
    try:
        jar.load(cookies_file, ignore_discard=True, ignore_expires=True)
        for c in jar:
            if c.value is not None:
                cookies[c.name] = c.value
    except Exception as e:
        log.debug("cookie load skipped for xh_fallback: %s", e)
    return cookies


def _proxies(proxy: str | None) -> dict[str, str] | None:
    return {"http": proxy, "https": proxy} if proxy else None


def _extract_initials(html_text: str) -> dict | None:
    """Extract JSON object assigned to `window.initials = {...}`."""
    m = re.search(r"window\.initials\s*=\s*\{", html_text)
    if not m:
        return None
    start = m.end() - 1
    try:
        obj, _ = json.JSONDecoder().raw_decode(html_text, start)
        return obj if isinstance(obj, dict) else None
    except Exception as e:
        log.debug("window.initials JSON decode failed: %s", e)
        return None


def _parse_height(label: object) -> int:
    m = _QUALITY_RE.search(str(label or ""))
    return int(m.group(1)) if m else 0


def _walk_streams(obj: object, m3u8s: list[str], mp4s: dict[int, str], hint_key: str = "") -> None:
    """Recursively discover HLS (.m3u8) and MP4 URLs inside nested xHamster source objects."""
    if isinstance(obj, str):
        u = obj.replace("\\/", "/")
        if u.startswith("http"):
            if ".m3u8" in u:
                m3u8s.append(u)
            elif ".mp4" in u:
                h = _parse_height(hint_key) or _parse_height(u)
                if h:
                    mp4s.setdefault(h, u)
    elif isinstance(obj, dict):
        # Handle {"quality": "1080p", "url": "https://..."} items
        q_hint = str(obj.get("quality") or obj.get("label") or hint_key)
        for k, v in obj.items():
            _walk_streams(v, m3u8s, mp4s, hint_key=q_hint if k in ("url", "fallback") else str(k))
    elif isinstance(obj, list):
        for item in obj:
            _walk_streams(item, m3u8s, mp4s, hint_key=hint_key)


def _collect_streams(initials: dict) -> tuple[str | None, dict[int, str]]:
    """Return (m3u8_url, {height: mp4_url}) from xHamster's window.initials."""
    m3u8s: list[str] = []
    mp4s: dict[int, str] = {}

    xp = initials.get("xplayerSettings") or {}
    vm = initials.get("videoModel") or {}
    for container in (
        xp.get("sources"),
        vm.get("sources"),
        vm.get("mp4File"),
        (initials.get("videoEntity") or {}).get("sources"),
    ):
        if container:
            _walk_streams(container, m3u8s, mp4s)

    # Prefer h264 / non-av1 m3u8 if multiple exist
    m3u8 = next((u for u in m3u8s if "av1" not in u.lower()), m3u8s[0] if m3u8s else None)
    return m3u8, mp4s


def _diagnose_block(body: str, status: int) -> str | None:
    low = body.lower()
    if any(k in low for k in ("verify your age", "age verification", "confirm your age", "age-verification")):
        return "Age Verification block on server IP (use /setproxy with a non-blocked country proxy)"
    if any(k in low for k in ("just a moment", "cf-chl", "cloudflare", "captcha")):
        return "Cloudflare/CAPTCHA challenge on server IP"
    if any(k in low for k in ("not available in your country", "geo-blocked", "restricted in your region")):
        return "Geo-blocked on server IP (use /setproxy)"
    if status == 403:
        return "HTTP 403 Forbidden from xHamster"
    if status == 404:
        return "Video not found (HTTP 404)"
    return None


async def _resolve_via_curl(
    url: str,
    cookies_file: str | None = None,
    proxy: str | None = None,
) -> tuple[dict | None, str | None]:
    """Fetch page with Chrome TLS fingerprint (curl_cffi) and parse window.initials."""
    from curl_cffi.requests import AsyncSession

    cookies = _load_cookies(cookies_file)
    headers = {
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://xhamster.com/",
    }
    diag: str | None = None

    async with AsyncSession(
        impersonate="chrome", timeout=25, allow_redirects=True, proxies=_proxies(proxy)
    ) as s:
        if cookies:
            s.cookies.update(cookies)
        for target in _candidate_urls(url):
            try:
                r = await s.get(target, headers=headers)
                body = r.text or ""
                if r.status_code >= 400 or not body:
                    diag = diag or _diagnose_block(body, r.status_code) or f"HTTP {r.status_code}"
                    continue

                initials = _extract_initials(body)
                m3u8, mp4s = _collect_streams(initials) if initials else (None, {})
                if not m3u8:
                    m = _M3U8_RE.search(body)
                    if m:
                        m3u8 = m.group(0).replace("\\/", "/")
                if not mp4s:
                    for mm in _MP4_RE.finditer(body):
                        h = int(mm.group(1))
                        mp4s.setdefault(h, mm.group(0).replace("\\/", "/"))

                if not m3u8 and not mp4s:
                    diag = diag or _diagnose_block(body, r.status_code)
                    continue

                vm = (initials or {}).get("videoModel") or {}
                author = vm.get("author") or {}
                title = vm.get("title") or ""
                if not title:
                    tm = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                    title = tm.group(1).strip() if tm else ""
                return (
                    {
                        "m3u8": m3u8,
                        "mp4s": mp4s,
                        "title": title,
                        "uploader": author.get("name") if isinstance(author, dict) else "",
                        "duration": vm.get("duration") or 0,
                        "id": str(vm.get("id") or vm.get("idHashSlug") or extract_video_id(url) or ""),
                        "referer": str(r.url) or target,
                    },
                    None,
                )
            except Exception as e:
                diag = diag or str(e)[:120]
                log.debug("curl_cffi xHamster fetch failed for %s: %s", target, e)

    return None, diag


async def _resolve_via_api(url: str) -> dict | None:
    """Secondary fallback using `unofficial-api-for-xhamster` if installed."""
    global _client
    try:
        from xhamster_api import Client
    except Exception:
        return None

    if _client is None:
        _client = Client()

    for target in _candidate_urls(url)[:2]:
        try:
            video = await _client.get_video(target)
            m3u8 = getattr(video, "m3u8_base_url", None)
            if m3u8 and str(m3u8).startswith("http"):
                return {
                    "m3u8": str(m3u8),
                    "mp4s": {},
                    "title": getattr(video, "title", "") or "",
                    "uploader": getattr(video, "uploader_name", "") or "",
                    "duration": getattr(video, "duration", 0) or 0,
                    "id": str(getattr(video, "video_id", "") or ""),
                    "referer": target,
                }
        except Exception as e:
            log.debug("xhamster_api failed for %s: %s", target, e)
    return None


async def resolve(url: str, cookies_file: str | None = None, proxy: str | None = None) -> dict:
    """Resolve xHamster stream URL(s) + metadata using curl_cffi first, then xhamster_api."""
    res, diag = await _resolve_via_curl(url, cookies_file=cookies_file, proxy=proxy)
    if res:
        return res
    res = await _resolve_via_api(url)
    if res:
        return res
    reason = diag or "no stream found (server IP may be age-gated/geo-blocked — try /setproxy)"
    raise RuntimeError(reason)


async def probe_template(
    m3u8: str,
    referer: str,
    cookies_file: str | None = None,
    proxy: str | None = None,
) -> dict[int, str]:
    """If the address has a `_TPL_` quality placeholder, find which qualities really exist."""
    from curl_cffi.requests import AsyncSession

    found: dict[int, str] = {}
    cookies = _load_cookies(cookies_file)
    async with AsyncSession(impersonate="chrome", timeout=20, proxies=_proxies(proxy)) as s:
        if cookies:
            s.cookies.update(cookies)

        async def check(h: int) -> None:
            u = m3u8.replace("_TPL_", f"{h}p")
            try:
                r = await s.get(u, headers={"Referer": referer})
                if r.status_code == 200 and "#EXTM3U" in r.text:
                    found[h] = u
            except Exception as e:
                log.debug("probe %sp failed: %s", h, e)

        await asyncio.gather(*(check(h) for h in HEIGHTS))
    return found
