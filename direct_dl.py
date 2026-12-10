"""Direct file URL prober & streaming downloader for non-video files
(APK, TXT, PDF, ZIP, RAR, EXE, DOC, CSV, JSON, images, etc.).
"""
from __future__ import annotations

import http.cookiejar
import logging
import mimetypes
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit

import downloader as dl
from config import Config

log = logging.getLogger(__name__)

# Extensions that should bypass yt-dlp and go straight to direct file download
DIRECT_FILE_EXTS = {
    ".apk", ".xapk", ".apkm", ".aab",
    ".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".log", ".ini", ".cfg", ".conf",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".rtf", ".epub", ".mobi",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst",
    ".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".iso", ".img", ".bin",
    ".srt", ".vtt", ".ass", ".ssa", ".sub",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".tiff",
    ".py", ".js", ".ts", ".sh", ".bat", ".ps1", ".sql", ".db", ".sqlite", ".css",
    ".ttf", ".otf", ".woff", ".woff2",
}

_SAFE_NAME_RE = re.compile(r"[^\w.\- ()\[\]]+", re.U)
_CD_UTF8_RE = re.compile(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", re.I)
_CD_PLAIN_RE = re.compile(r'filename\s*=\s*"?([^";\r\n]+)"?', re.I)


@dataclass
class FileMeta:
    url: str
    filename: str
    size: int | None
    content_type: str


@dataclass
class FileResult:
    path: Path
    filename: str
    size: int


def is_direct_file_url(url: str) -> bool:
    ext = Path(unquote(urlsplit(url).path)).suffix.lower()
    return ext in DIRECT_FILE_EXTS


def _load_cookies(cookies_file: str | None) -> dict[str, str]:
    if not cookies_file or not Path(cookies_file).is_file():
        return {}
    jar = http.cookiejar.MozillaCookieJar()
    try:
        jar.load(cookies_file, ignore_discard=True, ignore_expires=True)
        return {c.name: c.value for c in jar if c.value is not None}
    except Exception:
        return {}


def _proxies(cfg: Config) -> dict[str, str] | None:
    p = cfg.active_proxy
    return {"http": p, "https": p} if p else None


def _sanitize_name(name: str) -> str:
    name = Path(unquote(name).strip()).name
    name = _SAFE_NAME_RE.sub("_", name).strip(" ._")
    return name[:180] or "file.bin"


def _filename_from_headers(headers: dict, final_url: str, content_type: str) -> str:
    cd = headers.get("content-disposition") or headers.get("Content-Disposition") or ""
    if cd:
        m = _CD_UTF8_RE.search(cd) or _CD_PLAIN_RE.search(cd)
        if m:
            return _sanitize_name(m.group(1))
    path_name = Path(unquote(urlsplit(final_url).path)).name
    if path_name and "." in path_name:
        return _sanitize_name(path_name)
    ext = mimetypes.guess_extension((content_type or "").split(";")[0].strip()) or ".bin"
    if ext == ".jpe":
        ext = ".jpg"
    stem = _sanitize_name(path_name) if path_name else "download"
    return f"{stem}{ext}"


def _parse_int(val: object) -> int | None:
    try:
        n = int(str(val).strip())
        return n if n > 0 else None
    except Exception:
        return None


def probe_file(url: str, cfg: Config, referer: str | None = None) -> FileMeta | None:
    """Inspect a URL to see if it serves a downloadable file (APK, TXT, PDF, ZIP, etc.)."""
    from curl_cffi import requests as c_req

    headers = {"Accept-Language": "en-US,en;q=0.9"}
    if referer:
        headers["Referer"] = referer
    cookies = _load_cookies(cfg.active_cookies_file)
    proxies = _proxies(cfg)

    with c_req.Session(impersonate="chrome", proxies=proxies) as s:
        if cookies:
            s.cookies.update(cookies)

        r = None
        try:
            r = s.head(url, headers=headers, allow_redirects=True, timeout=20)
            if r.status_code >= 400 or (not r.headers.get("content-type") and not r.headers.get("content-disposition")):
                r = None
        except Exception:
            r = None

        if r is None:
            r = s.get(url, headers=headers, allow_redirects=True, timeout=25, stream=True)
            try:
                if r.status_code >= 400:
                    raise RuntimeError(f"HTTP {r.status_code}")
                hdrs = dict(r.headers)
                final_url = str(r.url) or url
            finally:
                r.close()
        else:
            hdrs = dict(r.headers)
            final_url = str(r.url) or url

    ctype = (hdrs.get("content-type") or hdrs.get("Content-Type") or "").split(";")[0].strip().lower()
    cd = (hdrs.get("content-disposition") or hdrs.get("Content-Disposition") or "").lower()
    is_attachment = "attachment" in cd

    # Ignore regular HTML webpages unless explicitly marked as an attachment
    if ctype in ("text/html", "application/xhtml+xml") and not is_attachment:
        return None

    size = _parse_int(hdrs.get("content-length") or hdrs.get("Content-Length"))
    filename = _filename_from_headers(hdrs, final_url, ctype)
    return FileMeta(url=final_url, filename=filename, size=size, content_type=ctype or "application/octet-stream")


def download_file(
    url: str,
    filename: str,
    workdir: Path,
    cfg: Config,
    cancel: threading.Event,
    on_progress: Callable[[str, float, float | None, float | None], None],
    referer: str | None = None,
) -> FileResult:
    """Stream-download any direct file URL with progress, cancel, and size-limit enforcement."""
    from curl_cffi import requests as c_req

    max_bytes = cfg.max_file_mb * 1024 * 1024
    headers = {"Accept-Language": "en-US,en;q=0.9"}
    if referer:
        headers["Referer"] = referer
    cookies = _load_cookies(cfg.active_cookies_file)
    proxies = _proxies(cfg)

    safe_name = _sanitize_name(filename)
    out_path = workdir / safe_name

    with c_req.Session(impersonate="chrome", proxies=proxies) as s:
        if cookies:
            s.cookies.update(cookies)
        r = s.get(url, headers=headers, allow_redirects=True, timeout=60, stream=True)
        try:
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}")
            total = _parse_int(r.headers.get("content-length") or r.headers.get("Content-Length"))
            if total and total > max_bytes:
                raise dl.TooBig()

            done = 0
            t0 = time.monotonic()
            with out_path.open("wb") as f:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if cancel.is_set():
                        raise dl.Cancelled()
                    if not chunk:
                        continue
                    done += len(chunk)
                    if done > max_bytes:
                        raise dl.TooBig()
                    f.write(chunk)
                    elapsed = max(time.monotonic() - t0, 0.001)
                    speed = done / elapsed
                    pct = (done / total * 100) if total else 0.0
                    eta = ((total - done) / speed) if (total and speed > 0) else None
                    on_progress("dl", pct, speed, eta)
        finally:
            r.close()

    return FileResult(path=out_path, filename=safe_name, size=out_path.stat().st_size)
