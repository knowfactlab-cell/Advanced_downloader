"""xHamster extractor fallback: mirror normalization, direct curl_cffi scraping
(window.initials HLS + MP4), and optional `unofficial-api-for-xhamster` fallback.

Used when yt-dlp's built-in extractor fails (e.g. regional mirror domains like
xhamster19.com / xhamster42.desi or Cloudflare / TLS bot checks).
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
_M3U8_RE = re.compile(r"https?:\\?/\\?/[^\s\"'<>\\]+\.m3u8[^\s\"'<>\\]*", re.I)
_client = None


def matches(url: str) -> bool:
    return bool(HOST_RE.match(url or ""))


def canonical_url(url: str) -> str:
    """Normalize regional/mobile xHamster mirrors (e.g. m.xhamster42.desi) to https://xhamster.com."""
    sp = urlsplit(url)
    return urlunsplit(("https", "xhamster.com", sp.path, sp.query, ""))


def _candidate_urls(url: str) -> list[str]:
    canon = canonical_url(url)
    return [canon, url] if canon != url else [url]


def _load_cookies(cookies_file: str | None) -> dict[str, str]:
    if not cookies_file or not Path(cookies_file).is_file():
        return {}
    jar = http.cookiejar.MozillaCookieJar()
    try:
        jar.load(cookies_file, ignore_discard=True, ignore_expires=True)
        return {c.name: c.value for c in jar if c.value is not None}
    except Exception as e:
        log.debug("cookie load skipped for xh_fallback: %s", e)
        return {}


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


def _collect_streams(initials: dict) -> tuple[str | None, dict[int, str]]:
    """Return (m3u8_url, {height: mp4_url}) from xHamster's window.initials."""
    sources = (
        (initials.get("xplayerSettings") or {}).get("sources")
        or (initials.get("videoModel") or {}).get("sources")
        or {}
    )
    m3u8: str | None = None
    mp4s: dict[int, str] = {}

    # 1) HLS (.m3u8)
    hls = sources.get("hls") or {}
    if isinstance(hls, str) and hls.startswith("http"):
        m3u8 = hls
    elif isinstance(hls, dict):
        for key in ("h264", "av1", "url", "fallback"):
            val = hls.get(key)
            if isinstance(val, str) and val.startswith("http"):
                m3u8 = val
                break
            if isinstance(val, dict):
                u = val.get("url") or val.get("fallback")
                if isinstance(u, str) and u.startswith("http"):
                    m3u8 = u
                    break
        if not m3u8:
            for val in hls.values():
                u = val.get("url") if isinstance(val, dict) else val
                if isinstance(u, str) and u.startswith("http"):
                    m3u8 = u
                    break

    # 2) Direct MP4 streams
    std = sources.get("standard") or sources.get("mp4") or {}
    if isinstance(std, dict):
        # Could be {"h264": [{"quality": "1080p", "url": "..."}]} or {"1080p": "https://..."}
        for k, v in std.items():
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and str(item.get("url", "")).startswith("http"):
                        h = _parse_height(item.get("quality") or item.get("label"))
                        if h:
                            mp4s.setdefault(h, item["url"])
            elif isinstance(v, str) and v.startswith("http"):
                h = _parse_height(k)
                if h:
                    mp4s.setdefault(h, v)
    elif isinstance(std, list):
        for item in std:
            if isinstance(item, dict) and str(item.get("url", "")).startswith("http"):
                h = _parse_height(item.get("quality") or item.get("label"))
                if h:
                    mp4s.setdefault(h, item["url"])

    return m3u8, mp4s


async def _resolve_via_curl(url: str, cookies_file: str | None = None) -> dict | None:
    """Fetch page with Chrome TLS fingerprint (curl_cffi) and parse window.initials."""
    from curl_cffi.requests import AsyncSession

    cookies = _load_cookies(cookies_file)
    headers = {
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://xhamster.com/",
    }
    last_err: Exception | None = None

    async with AsyncSession(impersonate="chrome", timeout=25, allow_redirects=True) as s:
        if cookies:
            s.cookies.update(cookies)
        for target in _candidate_urls(url):
            try:
                r = await s.get(target, headers=headers)
                body = r.text or ""
                if r.status_code >= 400 or not body:
                    continue
                initials = _extract_initials(body)
                m3u8, mp4s = _collect_streams(initials) if initials else (None, {})
                if not m3u8:
                    m = _M3U8_RE.search(body)
                    if m:
                        m3u8 = m.group(0).replace("\\/", "/")
                if not m3u8 and not mp4s:
                    continue

                vm = (initials or {}).get("videoModel") or {}
                author = vm.get("author") or {}
                title = vm.get("title") or ""
                if not title:
                    tm = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                    title = tm.group(1).strip() if tm else ""
                return {
                    "m3u8": m3u8,
                    "mp4s": mp4s,
                    "title": title,
                    "uploader": author.get("name") if isinstance(author, dict) else "",
                    "duration": vm.get("duration") or 0,
                    "id": str(vm.get("id") or vm.get("idHashSlug") or ""),
                    "referer": str(r.url) or target,
                }
            except Exception as e:
                last_err = e
                log.debug("curl_cffi xHamster fetch failed for %s: %s", target, e)

    if last_err:
        log.debug("curl_cffi xHamster exhausted: %s", last_err)
    return None


async def _resolve_via_api(url: str) -> dict | None:
    """Secondary fallback using `unofficial-api-for-xhamster` if installed."""
    global _client
    try:
        from xhamster_api import Client
    except Exception:
        return None

    if _client is None:
        _client = Client()

    for target in _candidate_urls(url):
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


async def resolve(url: str, cookies_file: str | None = None) -> dict:
    """Resolve xHamster stream URL(s) + metadata using curl_cffi first, then xhamster_api."""
    res = await _resolve_via_curl(url, cookies_file=cookies_file)
    if res:
        return res
    res = await _resolve_via_api(url)
    if res:
        return res
    raise RuntimeError("Could not extract xHamster stream (page may be geo-blocked or require cookies)")


async def probe_template(m3u8: str, referer: str, cookies_file: str | None = None) -> dict[int, str]:
    """If the address has a `_TPL_` quality placeholder, find which qualities really exist."""
    from curl_cffi.requests import AsyncSession

    found: dict[int, str] = {}
    cookies = _load_cookies(cookies_file)
    async with AsyncSession(impersonate="chrome", timeout=20) as s:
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
