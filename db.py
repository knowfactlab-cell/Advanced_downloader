from __future__ import annotations

import datetime
import sqlite3
import threading
import time
from pathlib import Path


def _today() -> str:
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


class DB:
    """Tiny SQLite wrapper: users, daily usage, and a Telegram file_id cache."""

    def __init__(self, path: Path):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users(
                    user_id INTEGER PRIMARY KEY, name TEXT, first_seen INTEGER, downloads INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS usage(
                    user_id INTEGER, day TEXT, count INTEGER DEFAULT 0, PRIMARY KEY(user_id, day));
                CREATE TABLE IF NOT EXISTS cache(
                    key TEXT PRIMARY KEY, file_id TEXT, created INTEGER);
                CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
                """
            )
            for col in ("lang TEXT", "pref TEXT"):  # settings columns (added later → migrate)
                try:
                    self.conn.execute(f"ALTER TABLE users ADD COLUMN {col}")
                except sqlite3.OperationalError:
                    pass

    def touch_user(self, uid: int, name: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO users(user_id, name, first_seen) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET name=excluded.name",
                (uid, name, int(time.time())),
            )

    def get_kv(self, key: str) -> str | None:
        with self.lock:
            row = self.conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_kv(self, key: str, value: str | None) -> None:
        with self.lock, self.conn:
            if value is None:
                self.conn.execute("DELETE FROM kv WHERE key=?", (key,))
            else:
                self.conn.execute("INSERT OR REPLACE INTO kv(key, value) VALUES(?,?)", (key, value))

    def get_settings(self, uid: int) -> tuple[str | None, str]:
        with self.lock:
            row = self.conn.execute("SELECT lang, pref FROM users WHERE user_id=?", (uid,)).fetchone()
        return (row[0], row[1] or "ask") if row else (None, "ask")

    def set_setting(self, uid: int, field: str, value: str) -> None:
        assert field in ("lang", "pref")
        with self.lock, self.conn:
            self.conn.execute(
                f"INSERT INTO users(user_id, name, first_seen, {field}) VALUES(?,?,?,?) "
                f"ON CONFLICT(user_id) DO UPDATE SET {field}=excluded.{field}",
                (uid, "", int(time.time()), value),
            )

    def user_stats(self, uid: int) -> tuple[int, int]:
        """(downloads today, downloads total)"""
        with self.lock:
            total = self.conn.execute("SELECT COALESCE(downloads,0) FROM users WHERE user_id=?", (uid,)).fetchone()
        return self.usage_today(uid), (total[0] if total else 0)

    def usage_today(self, uid: int) -> int:
        with self.lock:
            row = self.conn.execute(
                "SELECT count FROM usage WHERE user_id=? AND day=?", (uid, _today())
            ).fetchone()
        return row[0] if row else 0

    def add_usage(self, uid: int) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO usage(user_id, day, count) VALUES(?,?,1) "
                "ON CONFLICT(user_id, day) DO UPDATE SET count=count+1",
                (uid, _today()),
            )
            self.conn.execute("UPDATE users SET downloads=downloads+1 WHERE user_id=?", (uid,))

    def cache_get(self, key: str) -> str | None:
        with self.lock:
            row = self.conn.execute("SELECT file_id FROM cache WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def cache_put(self, key: str, file_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO cache(key, file_id, created) VALUES(?,?,?)",
                (key, file_id, int(time.time())),
            )

    def cache_delete(self, key: str) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM cache WHERE key=?", (key,))

    def stats(self) -> dict:
        with self.lock:
            q = self.conn.execute
            return {
                "users": q("SELECT COUNT(*) FROM users").fetchone()[0],
                "downloads": q("SELECT COALESCE(SUM(downloads),0) FROM users").fetchone()[0],
                "today": q("SELECT COALESCE(SUM(count),0) FROM usage WHERE day=?", (_today(),)).fetchone()[0],
                "cached": q("SELECT COUNT(*) FROM cache").fetchone()[0],
            }
