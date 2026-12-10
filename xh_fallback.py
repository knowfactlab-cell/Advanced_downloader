"""Optional fallback for xHamster using the `unofficial-api-for-xhamster` package
(https://github.com/EchterAlsFake/unofficial-api-for-xhamster, AGPLv3).

It is used ONLY to find the video's HLS (.m3u8) address when yt-dlp's own extractor fails.
The actual download/progress/cancel/upload still goes through the normal bot pipeline.
"""
from __future__ import annotations

import asyncio
import logging
import re

log = logging.getLogger(__name__)

HOST_RE = re.compile(r"https?://[^/]*(?:xhamster|xhms|xhday|xhvid)", re.I)
HEIGHTS = (2160, 1440, 1080, 720, 480, 240)
_client = None


def available() -> bool:
    try:
        import xhamster_api  # noqa: F401
        return True
    except Exception:
        return False


def matches(url: str) -> bool:
    return bool(HOST_RE.match(url)) and available()


async def resolve(url: str) -> dict:
    """Scrape the page with the library; return stream address + metadata."""
    global _client
    from xhamster_api import Client

    if _client is None:
        _client = Client()
    video = await _client.get_video(url)
    m3u8 = video.m3u8_base_url
    if not m3u8 or not str(m3u8).startswith("http"):
        raise RuntimeError("xhamster_api could not find a stream URL on this page")
    return {
        "m3u8": str(m3u8),
        "title": video.title,
        "uploader": video.uploader_name,
        "duration": video.duration,
        "id": str(video.video_id or ""),
    }


async def probe_template(m3u8: str, referer: str) -> dict[int, str]:
    """If the address has a `_TPL_` quality placeholder, find which qualities really exist."""
    from curl_cffi.requests import AsyncSession

    found: dict[int, str] = {}
    async with AsyncSession(impersonate="chrome", timeout=20) as s:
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
