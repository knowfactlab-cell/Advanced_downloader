"""yt-dlp wrapper: metadata, quality options, download + post-processing."""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import yt_dlp

from config import Config

log = logging.getLogger(__name__)

STD_HEIGHTS = (2160, 1440, 1080, 720, 480, 360)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Cancelled(Exception):
    pass


class TooBig(Exception):
    pass


@dataclass
class Result:
    path: Path
    thumb: Path | None
    title: str
    duration: float
    width: int
    height: int
    size: int


def clean_error(e: Exception) -> str:
    return _ANSI.sub("", str(e)).replace("ERROR: ", "").strip()[:300]


_YT_RE = re.compile(r"https?://(?:[^/]*\.)?(?:youtube\.com|youtu\.be|music\.youtube\.com)/", re.I)


def _is_youtube(url: str) -> bool:
    return bool(_YT_RE.match(url or ""))


def _ensure_js_runtimes() -> dict:
    """Make sure Deno/Node are discoverable by yt-dlp for YouTube EJS challenge solving."""
    deno_bin = Path.home() / ".deno" / "bin"
    if deno_bin.is_dir() and str(deno_bin) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{deno_bin}:{os.environ.get('PATH', '')}"
    runtimes: dict[str, dict] = {}
    deno = shutil.which("deno")
    if deno:
        runtimes["deno"] = {"path": deno}
    node = shutil.which("node")
    if node:
        runtimes["node"] = {"path": node}
    return runtimes


def _base_opts(
    cfg: Config,
    referer: str | None = None,
    url: str = "",
    yt_clients: list[str] | None = None,
    use_cookies: bool = True,
) -> dict:
    is_yt = _is_youtube(url)
    opts: dict = {
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
        "noplaylist": True,
        "playlist_items": "1",
        "retries": 3,
        "socket_timeout": 30,
        "remote_components": ["ejs:github"],
    }
    runtimes = _ensure_js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes

    cookies = cfg.active_cookies_file if use_cookies else None
    if cookies:
        opts["cookiefile"] = cookies
    if cfg.active_proxy:
        opts["proxy"] = cfg.active_proxy

    if is_yt and yt_clients:
        opts["extractor_args"] = {"youtube": {"player_client": yt_clients}}

    # Browser-like TLS fingerprint: gets past Cloudflare-style bot checks (skip on YouTube)
    if not is_yt:
        try:
            import curl_cffi  # noqa: F401
            from yt_dlp.networking.impersonate import ImpersonateTarget

            opts["impersonate"] = ImpersonateTarget.from_str("chrome")
        except Exception:
            pass
    if referer:
        from urllib.parse import urlsplit
        p = urlsplit(referer)
        opts["http_headers"] = {"Referer": referer, "Origin": f"{p.scheme}://{p.netloc}"}
    return opts


_YT_FALLBACK_ATTEMPTS: list[tuple[list[str] | None, bool]] = [
    (None, True),                                  # default yt-dlp + cookies + EJS
    (["tv", "web_safari", "mweb"], True),          # clients that work well with cookies
    (["android_vr", "tv", "web_embedded"], False), # cookieless fallback (bypasses PO-token drops)
]


# ---------------------------------------------------------------- metadata
def fetch_info(url: str, cfg: Config, referer: str | None = None) -> dict:
    attempts = _YT_FALLBACK_ATTEMPTS if _is_youtube(url) else [(None, True)]
    last_err: Exception | None = None
    info = None
    for yt_clients, use_cookies in attempts:
        try:
            opts = {**_base_opts(cfg, referer, url=url, yt_clients=yt_clients, use_cookies=use_cookies), "skip_download": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            break
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            if not _is_youtube(url) or ("requested format is not available" not in msg and "sign in to confirm" not in msg):
                raise
            log.info("YouTube fetch attempt (clients=%s, cookies=%s) failed: %s", yt_clients, use_cookies, clean_error(e))
    if info is None and last_err is not None:
        raise last_err
    if info and info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise yt_dlp.utils.DownloadError("Playlist is empty")
        info = entries[0]
    if not info:
        raise yt_dlp.utils.DownloadError("No video found")
    return info


def _has_v(f: dict) -> bool:
    return f.get("vcodec") not in (None, "none")


def _has_a(f: dict) -> bool:
    return f.get("acodec") not in (None, "none")


def _fsize(f: dict) -> int | None:
    return f.get("filesize") or f.get("filesize_approx")


def top_height(info: dict) -> int:
    return max([f["height"] for f in (info.get("formats") or []) if f.get("height") and _has_v(f)], default=0)


def estimate_size(info: dict, height: int | None) -> int | None:
    fmts = info.get("formats") or []
    vids = [f for f in fmts if _has_v(f) and (height is None or (f.get("height") or 0) <= height)]
    if not vids:
        return None
    best = max(vids, key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
    size = _fsize(best)
    if size is None:
        return None
    if not _has_a(best):
        auds = [f for f in fmts if _has_a(f) and not _has_v(f) and _fsize(f)]
        if auds:
            size += _fsize(max(auds, key=lambda f: f.get("tbr") or 0))
    return size


def _tag(h: int) -> str:
    return "4K" if h >= 2160 else "2K" if h >= 1440 else f"{h}p"


def quality_options(info: dict, max_bytes: int) -> list[dict]:
    """[{height: int|None, label: str, size: int|None}] — None height == best."""
    heights = [f["height"] for f in (info.get("formats") or []) if f.get("height") and _has_v(f)]
    top = max(heights, default=0)
    candidates = [(None, f"Best ({_tag(top)})" if top else "Best")]
    candidates += [(h, _tag(h)) for h in STD_HEIGHTS if top and h < top]
    out = []
    for h, label in candidates:
        size = estimate_size(info, h)
        if size and size > max_bytes:
            continue
        out.append({"height": h, "label": label, "size": size})
    return out


def debug_report(url: str, cfg: Config, referer: str | None = None) -> str:
    """Run yt-dlp verbosely (no download) and return the tail of its log."""
    import sys

    _ensure_js_runtimes()
    cmd = [sys.executable, "-m", "yt_dlp", "-v", "--skip-download", "--no-playlist", "--playlist-items", "1", "--remote-components", "ejs:github"]
    try:
        import curl_cffi  # noqa: F401
        cmd += ["--impersonate", "chrome"]
    except Exception:
        pass
    cookies = cfg.active_cookies_file
    if cookies:
        cmd += ["--cookies", cookies]
    if cfg.active_proxy:
        cmd += ["--proxy", cfg.active_proxy]
    if referer:
        cmd += ["--referer", referer]
    cmd.append(url)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        out = (p.stdout + "\n" + p.stderr).strip()
    except subprocess.TimeoutExpired:
        out = "Timed out after 120s"
    return _ANSI.sub("", out)[-3000:]


async def page_probe(url: str, referer: str | None = None, proxy: str | None = None) -> str:
    """Fetch the page like a Chrome browser and describe what came back (for /probe)."""
    from urllib.parse import urlsplit, urlunsplit

    from curl_cffi.requests import AsyncSession

    targets = [url]
    sp = urlsplit(url)
    if "xhamster" in sp.netloc and sp.netloc not in ("xhamster.com", "www.xhamster.com"):
        targets.append(urlunsplit((sp.scheme, "xhamster.com", sp.path, sp.query, "")))

    marks = ("just a moment", "cf-chl", "captcha", "m3u8", "window.initials", "age", "country", "login")
    lines: list[str] = []
    proxies = {"http": proxy, "https": proxy} if proxy else None
    async with AsyncSession(impersonate="chrome", timeout=25, allow_redirects=True, proxies=proxies) as s:
        try:
            c = await s.get("https://ipinfo.io/country", timeout=10)
            lines.append(f"server country: {c.text.strip()[:5]}")
        except Exception:
            lines.append("server country: ?")
        for u in targets:
            try:
                r = await s.get(u, headers={"Referer": referer} if referer else None)
                body = r.text or ""
                low = body.lower()
                title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                found = [m for m in marks if m in low]
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", body)))
                lines += [
                    f"\nGET {u}",
                    f"status: {r.status_code} | final: {str(r.url)[:120]}",
                    f"size: {len(body)} bytes | title: {(title.group(1).strip()[:100] if title else '-')}",
                    f"markers: {', '.join(found) or 'none'}",
                    f"text: {text.strip()[:250]}",
                ]
            except Exception as e:
                lines += [f"\nGET {u}", f"error: {clean_error(e)}"]
    return "\n".join(lines)[:3500]




def url_expiry_label(url: str) -> str | None:
    """Detect expiry timestamp in signed CDN URLs (YouTube expire=, Instagram oe=, etc.)."""
    import time
    from urllib.parse import parse_qs, urlsplit

    qs = parse_qs(urlsplit(url).query)
    now = int(time.time())
    ts: int | None = None
    for key in ("expire", "exp", "expires", "e"):
        vals = qs.get(key)
        if vals and vals[0].isdigit():
            v = int(vals[0])
            if now < v < now + 86400 * 30:
                ts = v
                break
    if ts is None and qs.get("oe"):  # Instagram/Facebook hex expiry
        try:
            v = int(qs["oe"][0], 16)
            if now < v < now + 86400 * 30:
                ts = v
        except ValueError:
            pass
    if ts is None:
        return None
    rem = max(0, ts - now)
    hrs, rem = divmod(rem, 3600)
    mins = rem // 60
    if hrs >= 24:
        return f"~{hrs // 24}d {hrs % 24}h"
    if hrs:
        return f"~{hrs}h {mins}m"
    return f"~{max(1, mins)}m"


def extract_stream_links(info: dict, urls: dict | None = None) -> list[dict]:
    """Extract original expiry-based direct stream/download URLs from yt-dlp info.

    Returns list of dicts: {label, kind, url, ext, size, expiry}
      kind: "playable" (video+audio), "hls", "video", "audio"
    """
    out: list[dict] = []
    seen_urls: set[str] = set()

    def _add(label: str, kind: str, u: str, ext: str = "", size: int | None = None) -> None:
        if not u or not u.startswith("http") or u in seen_urls:
            return
        seen_urls.add(u)
        out.append({
            "label": label,
            "kind": kind,
            "url": u,
            "ext": ext,
            "size": size,
            "expiry": url_expiry_label(u),
        })

    # If custom quality URL map exists (e.g. xHamster direct MP4/HLS fallback)
    if urls:
        for h in sorted([k for k in urls if isinstance(k, int)], reverse=True):
            u = urls[h]
            is_hls = ".m3u8" in u.lower()
            _add(_tag(h), "hls" if is_hls else "playable", u, "m3u8" if is_hls else "mp4")

    fmts = [f for f in (info.get("formats") or []) if str(f.get("url", "")).startswith("http")]

    # 1) Combined video+audio formats (directly playable & downloadable in browser)
    combined = [f for f in fmts if _has_v(f) and _has_a(f)]
    by_h: dict[int, dict] = {}
    for f in combined:
        h = int(f.get("height") or 0)
        proto = (f.get("protocol") or "").lower()
        is_direct = proto in ("https", "http", "") and ".m3u8" not in (f.get("url") or "").lower()
        rank = (1 if is_direct else 0, 1 if f.get("ext") == "mp4" else 0, f.get("tbr") or 0)
        cur = by_h.get(h)
        if cur is None:
            by_h[h] = f
        else:
            c_proto = (cur.get("protocol") or "").lower()
            c_direct = c_proto in ("https", "http", "") and ".m3u8" not in (cur.get("url") or "").lower()
            c_rank = (1 if c_direct else 0, 1 if cur.get("ext") == "mp4" else 0, cur.get("tbr") or 0)
            if rank > c_rank:
                by_h[h] = f

    best_combined_h = 0
    for h in sorted(by_h, reverse=True)[:4]:
        f = by_h[h]
        best_combined_h = max(best_combined_h, h)
        u = f["url"]
        is_hls = "m3u8" in (f.get("protocol") or "").lower() or ".m3u8" in u.lower()
        lbl = _tag(h) if h else (f.get("format_note") or "Best")
        _add(lbl, "hls" if is_hls else "playable", u, f.get("ext") or ("m3u8" if is_hls else "mp4"), _fsize(f))

    # 2) Higher-res video-only stream (if better than combined)
    vonly = [f for f in fmts if _has_v(f) and not _has_a(f) and (f.get("height") or 0) > best_combined_h]
    if vonly:
        best_v = max(
            vonly,
            key=lambda f: (
                f.get("height") or 0,
                1 if f.get("ext") == "mp4" else 0,
                1 if "m3u8" not in (f.get("protocol") or "").lower() else 0,
                f.get("tbr") or 0,
            ),
        )
        h = int(best_v.get("height") or 0)
        _add(f"{_tag(h)} (Video only)" if h else "Video only", "video", best_v["url"], best_v.get("ext") or "mp4", _fsize(best_v))

    # 3) Best audio-only stream
    aonly = [f for f in fmts if _has_a(f) and not _has_v(f)]
    if aonly:
        best_a = max(
            aonly,
            key=lambda f: (
                1 if f.get("ext") in ("m4a", "mp3") else 0,
                1 if "m3u8" not in (f.get("protocol") or "").lower() else 0,
                f.get("abr") or f.get("tbr") or 0,
            ),
        )
        abr = int(best_a.get("abr") or 0)
        lbl = f"Audio ({abr}kbps)" if abr else "Audio"
        _add(lbl, "audio", best_a["url"], best_a.get("ext") or "m4a", _fsize(best_a))

    # 4) Fallback to top-level info["url"] if nothing in formats
    if not out and str(info.get("url", "")).startswith("http"):
        u = info["url"]
        is_hls = ".m3u8" in u.lower()
        _add("Direct", "hls" if is_hls else "playable", u, info.get("ext") or ("m3u8" if is_hls else "mp4"))

    return out


# ---------------------------------------------------------------- download
def _format_selector(height: int | None) -> str:
    if height is None:
        return "bv*+ba/b"
    return f"bv*[height<={height}]+ba/b[height<={height}]/b"


def _probe(path: Path) -> tuple[float, int, int]:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60,
        )
        data = json.loads(out.stdout or "{}")
        v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
        return (
            float(data.get("format", {}).get("duration") or 0),
            int(v.get("width") or 0),
            int(v.get("height") or 0),
        )
    except Exception:
        return 0.0, 0, 0


def _small_thumb(src: Path) -> Path | None:
    dst = src.with_name("thumb_small.jpg")
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
             "-vf", "scale='min(320,iw)':-2", "-q:v", "5", str(dst)],
            capture_output=True, timeout=60,
        )
        return dst if r.returncode == 0 and dst.exists() else None
    except Exception:
        return None


def _pick_output(workdir: Path, info: dict) -> Path | None:
    for rd in info.get("requested_downloads") or []:
        p = Path(rd.get("filepath") or "")
        if p.is_file():
            return p
    files = [p for p in workdir.iterdir()
             if p.is_file() and p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".part", ".json"}]
    return max(files, key=lambda p: p.stat().st_size) if files else None


def download(
    url: str,
    mode: str,                      # "video" | "audio"
    height: int | None,
    workdir: Path,
    cfg: Config,
    cancel: threading.Event,
    on_progress: Callable[[str, float, float | None, float | None], None],
    referer: str | None = None,
) -> Result:
    def hook(d: dict) -> None:
        if cancel.is_set():
            raise Cancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            pct = done / total * 100 if total else 0
            on_progress("dl", pct, d.get("speed"), d.get("eta"))

    def pp_hook(d: dict) -> None:
        if cancel.is_set():
            raise Cancelled()
        if d.get("status") == "started":
            on_progress("pp", 100, None, None)

    attempts = _YT_FALLBACK_ATTEMPTS if _is_youtube(url) else [(None, True)]
    info = None
    last_err: Exception | None = None
    for yt_clients, use_cookies in attempts:
        opts = {
            **_base_opts(cfg, referer, url=url, yt_clients=yt_clients, use_cookies=use_cookies),
            "outtmpl": str(workdir / "%(id).60s.%(ext)s"),
            "restrictfilenames": True,
            "progress_hooks": [hook],
            "postprocessor_hooks": [pp_hook],
            "writethumbnail": True,
            "concurrent_fragment_downloads": 4,
            "max_filesize": cfg.max_file_mb * 1024 * 1024,
        }
        pps = [{"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"}]

        if mode == "audio":
            opts["format"] = "bestaudio/best"
            pps += [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
                {"key": "FFmpegMetadata"},
            ]
        else:
            # prefer H.264/AAC in MP4 so Telegram's built-in player works everywhere
            opts["format"] = _format_selector(height)
            opts["format_sort"] = ["res", "vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
            opts["merge_output_format"] = "mp4"
            pps += [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
        opts["postprocessors"] = pps

        # many parallel connections = much faster on throttled sites (YouTube etc.)
        if shutil.which("aria2c"):
            opts["external_downloader"] = {"dash": "native", "m3u8": "native", "default": "aria2c"}
            opts["external_downloader_args"] = {"aria2c": ["-x16", "-s16", "-k1M", "--file-allocation=none"]}

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            break
        except Cancelled:
            raise
        except Exception as e:
            if cancel.is_set():
                raise Cancelled() from e
            last_err = e
            msg = str(e).lower()
            if not _is_youtube(url) or ("requested format is not available" not in msg and "sign in to confirm" not in msg):
                raise
            log.info("YouTube download attempt (clients=%s, cookies=%s) failed: %s", yt_clients, use_cookies, clean_error(e))
    if info is None and last_err is not None:
        raise last_err

    if info and info.get("_type") == "playlist":
        info = next(iter([e for e in (info.get("entries") or []) if e]), {})

    path = _pick_output(workdir, info or {})
    if path is None:
        raise TooBig()  # yt-dlp skipped it because of max_filesize

    duration, w, h = _probe(path)
    thumb_src = next(iter(sorted(workdir.glob("*.jpg"))), None)
    thumb = _small_thumb(thumb_src) if thumb_src else None
    return Result(
        path=path, thumb=thumb,
        title=(info or {}).get("title") or path.stem,
        duration=duration or float((info or {}).get("duration") or 0),
        width=w, height=h, size=path.stat().st_size,
    )
