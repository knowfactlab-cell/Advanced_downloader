from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger(__name__)


def fmt_size(n: float | int | None) -> str:
    if not n:
        return "–"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return "–"


def fmt_dur(sec: float | int | None) -> str:
    if not sec:
        return "–"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def bar(pct: float, width: int = 10) -> str:
    filled = max(0, min(width, int(pct / 100 * width)))
    return "▰" * filled + "▱" * (width - filled)


class ProgressEditor:
    """Edits one Telegram message with throttling. `push` is safe from any thread."""

    def __init__(self, msg, loop: asyncio.AbstractEventLoop, buttons=None, interval: float = 3.0):
        self.msg = msg
        self.loop = loop
        self.buttons = buttons
        self.interval = interval
        self._last = 0.0
        self._text = ""
        self._lock = asyncio.Lock()

    def push(self, text: str, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last < self.interval:
            return
        self._last = now
        asyncio.run_coroutine_threadsafe(self._edit(text), self.loop)

    async def force(self, text: str) -> None:
        self._last = time.monotonic()
        await self._edit(text)

    async def _edit(self, text: str) -> None:
        async with self._lock:
            if text == self._text:
                return
            self._text = text
            try:
                await self.msg.edit(text, buttons=self.buttons)
            except Exception as e:  # message deleted, flood-wait, not modified…
                log.debug("progress edit skipped: %s", e)
