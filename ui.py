"""Menu screens: each function returns (html_text, button_rows)."""
from __future__ import annotations

from telethon import Button

from strings import LANG_NAMES

REPO_URL = "https://github.com/knowfactlab-cell/Advanced_downloader"
PREFS = ("ask", "best", "1080", "720", "480", "360", "mp3")


def _cb(label: str, data: str):
    return Button.inline(label, data=data.encode())


def back(tr, to: str = "main"):
    return [_cb(tr("btn_back"), f"m:{to}")]


def pref_label(tr, pref: str) -> str:
    return {"ask": tr("pref_ask"), "best": tr("pref_best"), "mp3": tr("pref_mp3")}.get(pref, f"{pref}p")


def main_menu(tr, name: str, is_admin: bool):
    rows = [
        [_cb(tr("btn_how"), "m:how"), _cb(tr("btn_sites"), "m:sites")],
        [_cb(tr("btn_settings"), "m:settings"), _cb(tr("btn_stats"), "m:stats")],
        [_cb(tr("btn_help"), "m:help"), Button.url("⭐ GitHub", REPO_URL)],
    ]
    if is_admin:
        rows.append([_cb(tr("btn_admin"), "m:admin")])
    return tr("welcome", name=name), rows


def how_screen(tr, max_mb: int):
    return tr("how", max_mb=max_mb), [back(tr)]


def help_screen(tr, max_mb: int):
    return tr("help", max_mb=max_mb), [back(tr)]


def sites_screen(tr):
    return tr("sites"), [back(tr)]


def stats_screen(tr, today: int, total: int, limit: int):
    lim = str(limit) if limit else tr("unlimited")
    return tr("stats_user", today=today, total=total, limit=lim), [back(tr)]


def settings_screen(tr, lang: str, pref: str):
    mark = lambda ok: "✅ " if ok else ""  # noqa: E731
    lang_row = [_cb(mark(code == lang) + name, f"s:lang:{code}") for code, name in LANG_NAMES.items()]
    row1 = [_cb(mark(p == pref) + pref_label(tr, p), f"s:pref:{p}") for p in ("ask", "best", "mp3")]
    row2 = [_cb(mark(p == pref) + pref_label(tr, p), f"s:pref:{p}") for p in ("1080", "720", "480", "360")]
    text = tr("settings", language=LANG_NAMES.get(lang, lang), mode=pref_label(tr, pref))
    return text, [lang_row, row1, row2, back(tr)]


def admin_screen(tr):
    rows = [
        [_cb(tr("btn_a_stats"), "ad:stats"), _cb(tr("btn_a_update"), "ad:update")],
        [_cb(tr("btn_a_debug"), "ad:debug"), _cb(tr("btn_a_probe"), "ad:probe")],
        [_cb(tr("btn_a_banner"), "ad:banner"), _cb(tr("btn_a_pic"), "ad:pic")],
        back(tr),
    ]
    return tr("admin_title"), rows


def admin_sub(tr, text: str):
    return text, [[_cb(tr("btn_back"), "ad:main")]]
