from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _ids(name: str) -> set[int]:
    raw = os.getenv(name, "").replace(" ", "")
    return {int(x) for x in raw.split(",") if x.lstrip("-").isdigit()}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str
    bot_token: str
    admin_ids: set[int]
    allowed_ids: set[int]
    max_file_mb: int
    max_concurrent: int
    daily_limit: int
    max_duration_min: int
    lang: str
    cookies_file: str | None
    proxy: str | None
    ytdlp_update_hours: int
    data_dir: Path
    download_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bot.db"

    @property
    def session_path(self) -> Path:
        return self.data_dir / "bot"

    @property
    def default_cookies_path(self) -> Path:
        return self.data_dir / "cookies.txt"

    @property
    def default_proxy_path(self) -> Path:
        return self.data_dir / "proxy.txt"

    @property
    def active_cookies_file(self) -> str | None:
        if self.cookies_file and Path(self.cookies_file).is_file():
            return self.cookies_file
        if self.default_cookies_path.is_file():
            return str(self.default_cookies_path)
        return None

    @property
    def active_proxy(self) -> str | None:
        if self.default_proxy_path.is_file():
            p = self.default_proxy_path.read_text(encoding="utf-8").strip()
            if p:
                return p
        return self.proxy


def _ensure_dir(path: Path, name: str) -> Path:
    """Create the folder; on read-only hosts fall back to /tmp so the bot still starts."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok")
        probe.unlink()
        return path
    except OSError:
        import tempfile

        fallback = Path(tempfile.gettempdir()) / "tgvidbot" / name
        fallback.mkdir(parents=True, exist_ok=True)
        print(f"[config] '{path}' is not writable -> using {fallback}")
        return fallback


def load_config() -> Config:
    missing = [k for k in ("API_ID", "API_HASH", "BOT_TOKEN") if not os.getenv(k)]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)} (see .env.example)")

    data_dir = _ensure_dir(Path(os.getenv("DATA_DIR") or "data"), "data")
    download_dir = _ensure_dir(Path(os.getenv("DOWNLOAD_DIR") or "downloads"), "downloads")

    return Config(
        api_id=int(os.environ["API_ID"]),
        api_hash=os.environ["API_HASH"],
        bot_token=os.environ["BOT_TOKEN"],
        admin_ids=_ids("ADMIN_IDS"),
        allowed_ids=_ids("ALLOWED_IDS"),
        max_file_mb=_int("MAX_FILE_MB", 2000),
        max_concurrent=max(1, _int("MAX_CONCURRENT", 2)),
        daily_limit=_int("DAILY_LIMIT", 0),
        max_duration_min=_int("MAX_DURATION_MIN", 0),
        lang=os.getenv("BOT_LANG", "hi").strip().lower() or "hi",
        cookies_file=os.getenv("COOKIES_FILE", "").strip() or None,
        proxy=os.getenv("PROXY", "").strip() or None,
        ytdlp_update_hours=_int("YTDLP_UPDATE_HOURS", 24),
        data_dir=data_dir,
        download_dir=download_dir,
    )
