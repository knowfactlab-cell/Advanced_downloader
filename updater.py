from __future__ import annotations

import asyncio
import os
import sys

SPEC = "yt-dlp[default,curl-cffi]"


async def _run(*args: str) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    out, _ = await proc.communicate()
    return proc.returncode or 0, out.decode(errors="ignore")


async def current_version() -> str:
    _, out = await _run(sys.executable, "-c", "import yt_dlp.version as v;print(v.__version__)")
    return out.strip().splitlines()[-1] if out.strip() else "?"


async def update_ytdlp() -> tuple[bool, str, str]:
    """Upgrade yt-dlp with pip. Returns (changed, old_version, new_version)."""
    old = await current_version()
    rc, out = await _run(sys.executable, "-m", "pip", "install", "-U", "--quiet", SPEC, "yt-dlp-ejs")
    if rc != 0:
        raise RuntimeError(out.strip()[-300:] or "pip failed")
    new = await current_version()
    return old != new, old, new


def restart() -> None:
    """Replace the current process with a fresh one (loads the new yt-dlp)."""
    os.execv(sys.executable, [sys.executable, *sys.argv])
