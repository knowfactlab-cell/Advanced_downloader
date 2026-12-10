from __future__ import annotations

import asyncio
import contextvars
import html
import logging
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from telethon import Button, TelegramClient, events
from telethon import utils as tl_utils
from telethon.tl.types import DocumentAttributeAudio, DocumentAttributeVideo

import direct_dl
import downloader as dl
import xh_fallback as xh
from config import Config
from db import DB
import ui
from images import set_profile_photo, to_square_jpeg
from strings import t
from updater import restart, update_ytdlp
from utils import ProgressEditor, bar, fmt_dur, fmt_size

log = logging.getLogger(__name__)

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
REF_RE = re.compile(r"\bref(?:erer)?\s*=\s*(https?://[^\s<>\"']+)", re.I)
PENDING_TTL = 1800  # seconds a quality menu stays valid
ASSETS = Path(__file__).parent / "assets"


@dataclass
class Pending:
    user_id: int
    chat_id: int
    reply_to: int
    url: str
    meta: dict
    referer: str | None = None
    created: float = field(default_factory=time.time)


@dataclass
class Job:
    user_id: int
    cancel: threading.Event
    task: asyncio.Task | None = None


class VideoBot:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.db = DB(cfg.db_path)
        self.client = TelegramClient(str(cfg.session_path), cfg.api_id, cfg.api_hash)
        self.client.parse_mode = "html"
        self.sem = asyncio.Semaphore(cfg.max_concurrent)
        self.pending: dict[str, Pending] = {}
        self.jobs: dict[str, Job] = {}
        self._lang_var: contextvars.ContextVar[str] = contextvars.ContextVar("lang", default=cfg.lang)
        self.commands = {
            "/start": self.cmd_start,
            "/menu": self.cmd_start,
            "/help": self.cmd_help,
            "/settings": self.cmd_settings,
            "/mystats": self.cmd_mystats,
            "/me": self.cmd_mystats,
            "/sites": self.cmd_sites,
            "/stats": self.cmd_stats,
            "/update": self.cmd_update,
            "/debug": self.cmd_debug,
            "/probe": self.cmd_probe,
            "/setpic": self.cmd_setpic,
            "/setbanner": self.cmd_setbanner,
            "/setcookies": self.cmd_setcookies,
            "/setproxy": self.cmd_setproxy,
        }
        self.client.add_event_handler(self.on_message, events.NewMessage(incoming=True))
        self.client.add_event_handler(self.on_callback, events.CallbackQuery())

    # ------------------------------------------------------------ helpers
    def tr(self, key: str, **kw) -> str:
        return t(self._lang_var.get(), key, **kw)

    def user_lang(self, uid: int) -> str:
        return self.db.get_settings(uid)[0] or self.cfg.lang

    async def _edit(self, event, text: str, rows) -> None:
        try:
            await event.edit(text, buttons=rows)
        except Exception as e:  # "message not modified" etc.
            log.debug("menu edit skipped: %s", e)

    def is_admin(self, uid: int) -> bool:
        return uid in self.cfg.admin_ids

    def is_allowed(self, uid: int) -> bool:
        return not self.cfg.allowed_ids or uid in self.cfg.allowed_ids or self.is_admin(uid)

    @property
    def max_bytes(self) -> int:
        return self.cfg.max_file_mb * 1024 * 1024

    def _purge_pending(self) -> None:
        now = time.time()
        for k in [k for k, p in self.pending.items() if now - p.created > PENDING_TTL]:
            del self.pending[k]

    def _caption(self, p: Pending) -> str:
        title = html.escape(p.meta["title"][:200])
        return f'{title}\n🔗 <a href="{html.escape(p.meta["url"], quote=True)}">Source</a>'

    async def notify_admins(self, text: str) -> None:
        for uid in self.cfg.admin_ids:
            try:
                await self.client.send_message(uid, text)
            except Exception as e:
                log.debug("admin notify failed for %s: %s", uid, e)

    # ------------------------------------------------------------ lifecycle
    async def run(self) -> None:
        await self.client.start(bot_token=self.cfg.bot_token)
        me = await self.client.get_me()
        log.info("Started as @%s", me.username)
        await self._register_commands()
        await self.notify_admins(f"✅ Bot started (@{me.username})")
        if os.getenv("PORT", "").isdigit():  # hosts that insist on an open HTTP port (health check)
            asyncio.create_task(self._health_server(int(os.environ["PORT"])))
        if self.cfg.ytdlp_update_hours > 0:
            asyncio.create_task(self._auto_update_loop())
        await self.client.run_until_disconnected()

    async def _register_commands(self) -> None:
        """Fill Telegram's blue «Menu» button with the public commands."""
        try:
            from telethon.tl.functions.bots import SetBotCommandsRequest
            from telethon.tl.types import BotCommand, BotCommandScopeDefault

            cmds = [
                ("start", "🏠 Main menu"), ("settings", "⚙️ Settings"), ("mystats", "📊 My stats"),
                ("sites", "🌐 Supported sites"), ("help", "❓ Help"), ("dl", "📥 Download a link"),
            ]
            await self.client(SetBotCommandsRequest(
                scope=BotCommandScopeDefault(), lang_code="",
                commands=[BotCommand(command=c, description=d) for c, d in cmds],
            ))
        except Exception as e:
            log.warning("could not register bot commands: %s", e)

    async def _health_server(self, port: int) -> None:
        async def handle(reader, writer):
            try:
                await asyncio.wait_for(reader.read(1024), timeout=5)
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
                await writer.drain()
            except Exception:
                pass
            finally:
                writer.close()

        server = await asyncio.start_server(handle, "0.0.0.0", port)
        log.info("Health endpoint listening on :%s", port)
        async with server:
            await server.serve_forever()

    async def _auto_update_loop(self) -> None:
        while True:
            await asyncio.sleep(self.cfg.ytdlp_update_hours * 3600)
            try:
                changed, old, new = await update_ytdlp()
            except Exception as e:
                log.warning("auto-update failed: %s", e)
                continue
            if changed:
                await self.notify_admins(f"🔄 yt-dlp updated: {old} → {new}. Restarting when idle…")
                await self._restart_when_idle()

    async def _restart_when_idle(self) -> None:
        while self.jobs:
            await asyncio.sleep(10)
        restart()

    # ------------------------------------------------------------ message router
    async def on_message(self, event: events.NewMessage.Event) -> None:
        if event.out or not event.sender_id:
            return
        text = (event.raw_text or "").strip()
        if not text:
            return
        uid = event.sender_id
        if not self.is_allowed(uid):
            if event.is_private:
                await event.reply(self.tr("not_allowed", uid=uid))
            return
        sender = await event.get_sender()
        self.db.touch_user(uid, getattr(sender, "first_name", "") or "")
        self._lang_var.set(self.user_lang(uid))

        if text.startswith("/"):
            cmd, _, arg = text.partition(" ")
            cmd = cmd.split("@")[0].lower()
            if cmd in ("/dl", "/download"):
                await self.handle_link(event, arg)
            elif cmd in self.commands:
                await self.commands[cmd](event, arg.strip())
            return
        if event.is_private:
            await self.handle_link(event, text)

    # ------------------------------------------------------------ commands
    async def cmd_start(self, event, arg: str) -> None:
        sender = await event.get_sender()
        name = html.escape(getattr(sender, "first_name", "") or "friend")
        text, rows = ui.main_menu(self.tr, name, self.is_admin(event.sender_id))
        media = self.db.get_kv("banner") or (str(ASSETS / "banner.jpg") if (ASSETS / "banner.jpg").is_file() else None)
        if media:
            try:
                sent = await self.client.send_file(event.chat_id, media, caption=text, buttons=rows)
                if not self.db.get_kv("banner"):  # local file → remember Telegram's file_id
                    self.db.set_kv("banner", tl_utils.pack_bot_file_id(sent.media))
                return
            except Exception as e:
                log.warning("banner send failed (%s) — falling back to text", e)
                self.db.set_kv("banner", None)
        await event.reply(text, buttons=rows)

    async def _event_image(self, event):
        """The photo/image attached to this message, or to the message it replies to."""
        msgs = [event.message]
        if getattr(event, "is_reply", False):
            msgs.append(await event.get_reply_message())
        for m in msgs:
            if m and (m.photo or (m.document and (m.document.mime_type or "").startswith("image/"))):
                return m
        return None

    async def cmd_setbanner(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        if arg.lower() == "clear":
            self.db.set_kv("banner", None)
            await event.reply(self.tr("banner_cleared"))
            return
        m = await self._event_image(event)
        if m is None or not m.photo:
            await event.reply(self.tr("banner_need_photo"))
            return
        self.db.set_kv("banner", tl_utils.pack_bot_file_id(m.photo))
        await event.reply(self.tr("banner_saved"))

    async def cmd_setpic(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        m = await self._event_image(event)
        if m is not None:
            data = await m.download_media(file=bytes)
        elif (ASSETS / "profile.png").is_file():
            data = (ASSETS / "profile.png").read_bytes()
        else:
            await event.reply(self.tr("pic_no_default"))
            return
        msg = await event.reply(self.tr("pic_uploading"))
        ok, err = await asyncio.to_thread(set_profile_photo, self.cfg.bot_token, to_square_jpeg(data))
        await msg.edit(self.tr("pic_ok") if ok else self.tr("pic_fail", err=html.escape(err or "unknown")))

    async def cmd_setcookies(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        sub = arg.lower().strip()
        dst = self.cfg.default_cookies_path
        if sub == "clear":
            if dst.is_file():
                dst.unlink()
                await event.reply("🗑️ Saved <code>cookies.txt</code> deleted.")
            else:
                await event.reply("ℹ️ Koi saved <code>cookies.txt</code> nahi mili.")
            return

        doc_msg = None
        msgs = [event.message]
        if getattr(event, "is_reply", False):
            msgs.append(await event.get_reply_message())
        for m in msgs:
            if m and m.document:
                doc_msg = m
                break

        if doc_msg is None:
            active = self.cfg.active_cookies_file
            status = f"✅ Active: <code>{html.escape(active)}</code>" if active else "❌ Koi cookies file active nahi hai."
            await event.reply(
                f"{status}\n\n"
                "Cookies upload karne ke liye apni <code>cookies.txt</code> file bhejo aur caption mein "
                "<code>/setcookies</code> likho (ya file par reply karke <code>/setcookies</code> bhejo).\n"
                "Hatane ke liye: <code>/setcookies clear</code>"
            )
            return

        raw = await doc_msg.download_media(file=bytes)
        if not raw:
            await event.reply("❌ File download nahi ho paayi.")
            return
        try:
            content = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            await event.reply("❌ Ye valid text/Netscape <code>cookies.txt</code> file nahi lag rahi.")
            return

        lines = [ln for ln in content.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        if not lines:
            await event.reply("❌ File mein koi valid cookie entries nahi mili.")
            return

        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        note = ""
        if self.cfg.cookies_file and Path(self.cfg.cookies_file).is_file() and str(dst) != self.cfg.cookies_file:
            note = f"\n⚠️ Note: <code>COOKIES_FILE</code> env var (<code>{html.escape(self.cfg.cookies_file)}</code>) pehle priority par hai."
        await event.reply(f"✅ <b>{len(lines)}</b> cookies saved! Turant active ho gayi hain (restart ki zaroorat nahi).{note}")

    async def cmd_setproxy(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        val = arg.strip()
        dst = self.cfg.default_proxy_path
        if not val:
            active = self.cfg.active_proxy
            status = f"✅ Active proxy: <code>{html.escape(active)}</code>" if active else "❌ Koi proxy set nahi hai."
            await event.reply(
                f"{status}\n\n"
                "Geo-blocked sites (jaise xHamster US-state block) ke liye proxy set karo:\n"
                "<code>/setproxy http://user:pass@host:port</code> ya <code>/setproxy socks5://host:port</code>\n"
                "Hatane ke liye: <code>/setproxy clear</code>"
            )
            return
        if val.lower() == "clear":
            if dst.is_file():
                dst.unlink()
            await event.reply("🗑️ Saved proxy removed.")
            return
        if not re.match(r"^(?:https?|socks5h?|socks4)://\S+$", val, re.I):
            await event.reply("❌ Valid proxy URL bhejo (e.g. <code>http://host:port</code> ya <code>socks5://host:port</code>).")
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(val, encoding="utf-8")
        await event.reply("✅ Proxy saved! Turant active ho gaya hai (restart ki zaroorat nahi).")

    async def cmd_help(self, event, arg: str) -> None:
        text, rows = ui.help_screen(self.tr, self.cfg.max_file_mb)
        await event.reply(text, buttons=rows)

    async def cmd_settings(self, event, arg: str) -> None:
        lang, pref = self.db.get_settings(event.sender_id)
        text, rows = ui.settings_screen(self.tr, lang or self.cfg.lang, pref)
        await event.reply(text, buttons=rows)

    async def cmd_mystats(self, event, arg: str) -> None:
        today, total = self.db.user_stats(event.sender_id)
        text, rows = ui.stats_screen(self.tr, today, total, self.cfg.daily_limit)
        await event.reply(text, buttons=rows)

    async def cmd_sites(self, event, arg: str) -> None:
        text, rows = ui.sites_screen(self.tr)
        await event.reply(text, buttons=rows)

    def _admin_stats_text(self) -> str:
        s = self.db.stats()
        disk = shutil.disk_usage(self.cfg.download_dir)
        return (
            "📊 <b>Bot stats</b>\n\n"
            f"👥 Users: <b>{s['users']}</b>\n"
            f"⬇️ Downloads: <b>{s['downloads']}</b> (today {s['today']})\n"
            f"🗂 Cached files: <b>{s['cached']}</b>\n"
            f"⚙️ Active jobs: <b>{len(self.jobs)}</b>\n"
            f"💾 Disk free: <b>{fmt_size(disk.free)}</b>"
        )

    async def cmd_stats(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        await event.reply(self._admin_stats_text())

    async def cmd_debug(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        m = URL_RE.search(arg or "")
        if not m:
            await event.reply("Usage: <code>/debug https://link</code>")
            return
        msg = await event.reply("🔬 Running yt-dlp -v …")
        ref_m = REF_RE.search(arg)
        out = await asyncio.to_thread(dl.debug_report, m.group(0), self.cfg, ref_m.group(1) if ref_m else None)
        await msg.edit(f"<pre>{html.escape(out or '(no output)')}</pre>")

    async def cmd_probe(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        m = URL_RE.search(arg or "")
        if not m:
            await event.reply("Usage: <code>/probe https://link</code>")
            return
        msg = await event.reply("🔬 Fetching page…")
        try:
            out = await dl.page_probe(m.group(0), proxy=self.cfg.active_proxy)
        except Exception as e:
            out = f"probe failed: {dl.clean_error(e)}"
        await msg.edit(f"<pre>{html.escape(out)}</pre>")

    async def cmd_update(self, event, arg: str) -> None:
        if not self.is_admin(event.sender_id):
            return
        msg = await event.reply(self.tr("admin_updating"))
        await msg.edit(await self._do_update())

    # ------------------------------------------------------------ link → quality menu
    async def handle_link(self, event, text: str) -> None:
        m = URL_RE.search(text or "")
        if not m:
            await event.reply(self.tr("no_link"))
            return
        ref_m = REF_RE.search(text)
        referer = ref_m.group(1) if ref_m else None
        if referer and m.group(0) == referer:  # first URL was the ref itself
            m = next((x for x in URL_RE.finditer(text) if x.group(0) != referer), m)
        url = m.group(0)
        uid = event.sender_id
        is_admin = self.is_admin(uid)

        if self.cfg.daily_limit and not is_admin and self.db.usage_today(uid) >= self.cfg.daily_limit:
            await event.reply(self.tr("daily_limit", n=self.cfg.daily_limit))
            return

        msg = await event.reply(self.tr("fetching"))

        # 1) Direct non-video file links (.apk, .txt, .pdf, .zip, etc.)
        if direct_dl.is_direct_file_url(url):
            try:
                fmeta = await asyncio.to_thread(direct_dl.probe_file, url, self.cfg, referer)
            except Exception as e:
                await msg.edit(self.tr("fetch_failed", err=html.escape(dl.clean_error(e))))
                return
            if fmeta is not None:
                await self._prepare_file_pending(event, msg, uid, url, fmeta, referer)
                return

        dl_url, dl_ref, urls, options = url, referer, {}, None
        try:
            info = await asyncio.to_thread(dl.fetch_info, url, self.cfg, referer)
        except Exception as e:
            if not xh.matches(url):
                # Fallback: URL may be an extension-less direct file download (GitHub release, CDN, etc.)
                try:
                    fmeta = await asyncio.to_thread(direct_dl.probe_file, url, self.cfg, referer)
                except Exception:
                    fmeta = None
                if fmeta is not None:
                    await self._prepare_file_pending(event, msg, uid, url, fmeta, referer)
                    return
                await msg.edit(self.tr("fetch_failed", err=html.escape(dl.clean_error(e))))
                return
            canon = xh.canonical_url(url)
            info = None
            if canon != url:
                try:
                    log.info("yt-dlp failed on xHamster mirror — retrying canonical %s", canon)
                    info = await asyncio.to_thread(dl.fetch_info, canon, self.cfg, referer)
                    dl_url = canon
                except Exception as e_canon:
                    log.info("yt-dlp canonical retry failed (%s)", dl.clean_error(e_canon))
            if info is None:
                log.info("yt-dlp failed for xHamster link (%s) — trying xh_fallback", dl.clean_error(e))
                try:
                    info, dl_url, dl_ref, urls, options = await self._xh_fallback(url)
                except Exception as e2:
                    log.warning("xh_fallback failed: %s", e2)
                    err = f"yt-dlp: {dl.clean_error(e)}\nfallback: {dl.clean_error(e2)}"
                    await msg.edit(self.tr("fetch_failed", err=html.escape(err[:400])))
                    return

        if info.get("is_live"):
            await msg.edit(self.tr("live"))
            return
        dur = info.get("duration") or 0
        if self.cfg.max_duration_min and dur > self.cfg.max_duration_min * 60 and not is_admin:
            await msg.edit(self.tr("too_long", max_min=self.cfg.max_duration_min))
            return

        meta = {
            "kind": "video",
            "title": info.get("title") or "video",
            "uploader": info.get("uploader") or info.get("channel") or "–",
            "duration": dur,
            "url": info.get("webpage_url") or url,
            "key": f"{info.get('extractor_key', 'x')}:{info.get('id') or url}",
            "options": options or dl.quality_options(info, self.max_bytes),
            "urls": urls,
            "streams": dl.extract_stream_links(info, urls),
            "top": max([k for k in urls if k], default=0) or dl.top_height(info),
        }
        self._purge_pending()
        token = uuid.uuid4().hex[:8]
        pend = Pending(uid, event.chat_id, event.message.id, dl_url, meta, dl_ref)
        self.pending[token] = pend

        # user chose a fixed download mode in Settings → skip the menu
        pref = self.db.get_settings(uid)[1]
        if pref != "ask":
            mode, height = self._resolve_pref(pref, meta)
            self._start_job(token, pend, mode, height, msg)
            return

        # Ask user: Download to Telegram OR extract original Stream / Direct Link
        rows = [
            [
                Button.inline("⬇️ Download", data=f"act:{token}:dl".encode()),
                Button.inline("🔗 Stream Link", data=f"act:{token}:stream".encode()),
            ],
            [Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())],
        ]
        await msg.edit(
            f"🎬 <b>{html.escape(meta['title'][:150])}</b>\n"
            f"👤 {html.escape(meta['uploader'][:60])} · ⏱ {fmt_dur(dur)}\n\n"
            "Kya karna hai? Neeche se choose karo:",
            buttons=rows,
        )

    async def _prepare_file_pending(self, event, msg, uid: int, orig_url: str, fmeta: direct_dl.FileMeta, referer: str | None) -> None:
        if fmeta.size and fmeta.size > self.max_bytes:
            await msg.edit(self.tr("too_big", max_mb=self.cfg.max_file_mb))
            return
        meta = {
            "kind": "file",
            "title": fmeta.filename,
            "filename": fmeta.filename,
            "size": fmeta.size,
            "content_type": fmeta.content_type,
            "url": orig_url,
            "direct_url": fmeta.url,
            "key": f"file:{fmeta.url}",
        }
        self._purge_pending()
        token = uuid.uuid4().hex[:8]
        pend = Pending(uid, event.chat_id, event.message.id, fmeta.url, meta, referer)
        self.pending[token] = pend

        size_str = fmt_size(fmeta.size) if fmeta.size else "unknown"
        rows = [
            [
                Button.inline("📄 Upload Document", data=f"doc:{token}".encode()),
                Button.inline("🔗 Direct Link", data=f"act:{token}:stream".encode()),
            ],
            [Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())],
        ]
        await msg.edit(
            f"📄 <b>{html.escape(fmeta.filename[:150])}</b>\n"
            f"📦 Size: <b>{size_str}</b> · <code>{html.escape(fmeta.content_type)}</code>\n\n"
            "Document upload karna hai ya direct link chahiye?",
            buttons=rows,
        )

    async def _show_quality_menu(self, target, token: str, pend: Pending) -> None:
        meta = pend.meta
        rows, row = [], []
        for o in meta["options"]:
            label = o["label"] + (f" · {fmt_size(o['size'])}" if o["size"] else "")
            row.append(Button.inline(label, data=f"v:{token}:{o['height'] or 'best'}".encode()))
            if len(row) == 2:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([
            Button.inline(self.tr("btn_audio"), data=f"a:{token}".encode()),
            Button.inline("🔗 Stream Link", data=f"act:{token}:stream".encode()),
        ])
        rows.append([Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())])
        await target.edit(
            self.tr(
                "choose",
                title=html.escape(meta["title"][:150]),
                uploader=html.escape(meta["uploader"][:60]),
                dur=fmt_dur(meta.get("duration") or 0),
            ),
            buttons=rows,
        )

    async def _show_stream_links(self, target, token: str, pend: Pending) -> None:
        meta = pend.meta
        if meta.get("kind") == "file":
            durl = meta["direct_url"]
            exp = dl.url_expiry_label(durl)
            exp_line = f"\n⏳ Expires: <b>{exp}</b>" if exp else ""
            size_str = fmt_size(meta["size"]) if meta.get("size") else "unknown"
            rows = []
            if len(durl) <= 1024:
                rows.append([Button.url("🌐 Open / Download in Browser", durl)])
            rows.append([
                Button.inline("📄 Upload Document", data=f"doc:{token}".encode()),
                Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode()),
            ])
            await target.edit(
                f"🔗 <b>Direct File Link</b>\n"
                f"📄 <b>{html.escape(meta['filename'][:150])}</b> ({size_str}){exp_line}\n\n"
                f'👉 <a href="{html.escape(durl, quote=True)}">Direct Download Link</a>',
                buttons=rows,
                link_preview=False,
            )
            return

        streams: list[dict] = meta.get("streams") or []
        if not streams:
            rows = [
                [Button.inline("⬇️ Download Instead", data=f"act:{token}:dl".encode())],
                [Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())],
            ]
            await target.edit(
                "⚠️ Is video ke liye direct browser stream link extract nahi ho paaya. Neeche se Telegram par download kar sakte ho:",
                buttons=rows,
            )
            return

        kind_icons = {"playable": "▶️", "hls": "📡", "video": "🎞️", "audio": "🎵"}
        lines = [
            f"🔗 <b>Original Stream / Download Links</b>",
            f"🎬 <b>{html.escape(meta['title'][:120])}</b> · ⏱ {fmt_dur(meta.get('duration') or 0)}",
            "",
        ]
        best_browser_url = None
        for s in streams[:6]:
            icon = kind_icons.get(s["kind"], "🔗")
            bits = [s["label"]]
            if s.get("ext"):
                bits.append(s["ext"].upper())
            if s.get("size"):
                bits.append(fmt_size(s["size"]))
            if s.get("expiry"):
                bits.append(f"⏳ {s['expiry']}")
            desc = " · ".join(bits)
            u = s["url"]
            if best_browser_url is None and s["kind"] in ("playable", "hls"):
                best_browser_url = u
            lines.append(f'{icon} <a href="{html.escape(u, quote=True)}">{html.escape(desc)}</a>')

        if best_browser_url is None:
            best_browser_url = streams[0]["url"]

        lines.append("\n💡 <i>Browser mein open karke seedha play ya download kar sakte ho. Ye original temporary links hain aur kuch ghanton baad expire ho jaate hain.</i>")
        rows = []
        if best_browser_url and len(best_browser_url) <= 1024:
            rows.append([Button.url("▶️ Play / Open in Browser", best_browser_url)])
        rows.append([
            Button.inline("⬇️ Download to Telegram", data=f"act:{token}:dl".encode()),
            Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode()),
        ])
        await target.edit("\n".join(lines)[:3900], buttons=rows, link_preview=False)

    @staticmethod
    def _resolve_pref(pref: str, meta: dict) -> tuple[str, int | None]:
        """Turn the saved download mode into (mode, height) for this particular video."""
        if pref == "mp3":
            return "audio", None
        if pref == "best" or not pref.isdigit():
            return "video", None
        want, top = int(pref), meta.get("top") or 0
        if top and top <= want:
            return "video", None
        heights = [o["height"] for o in meta["options"] if o["height"]]
        below = [h for h in heights if h <= want]
        if below:
            return "video", max(below)
        return ("video", min(heights)) if heights else ("video", None)

    def _start_job(self, token: str, pend: Pending, mode: str, height, msg) -> None:
        self.pending.pop(token, None)
        job = Job(pend.user_id, threading.Event())
        self.jobs[token] = job
        job.task = asyncio.create_task(self.run_job(token, pend, mode, height, msg, job.cancel))

    def _start_file_job(self, token: str, pend: Pending, msg) -> None:
        self.pending.pop(token, None)
        job = Job(pend.user_id, threading.Event())
        self.jobs[token] = job
        job.task = asyncio.create_task(self.run_file_job(token, pend, msg, job.cancel))

    async def _xh_fallback(self, url: str):
        """Resolve xHamster streams (HLS m3u8 or direct MP4s) and build download metadata."""
        cookies = self.cfg.active_cookies_file
        proxy = self.cfg.active_proxy
        res = await xh.resolve(url, cookies_file=cookies, proxy=proxy)
        ref = res.get("referer") or xh.canonical_url(url)
        m3u8 = res.get("m3u8")
        mp4s: dict[int, str] = res.get("mp4s") or {}
        urls, options, info, dl_url = {}, None, None, None

        if m3u8:
            try:
                if "_TPL_" in m3u8:  # quality placeholder → probe the real ones
                    hmap = await xh.probe_template(m3u8, ref, cookies_file=cookies, proxy=proxy)
                    if not hmap:
                        raise RuntimeError("no playable quality found")
                    best = max(hmap)
                    info = await asyncio.to_thread(dl.fetch_info, hmap[best], self.cfg, ref)
                    urls = {None: hmap[best], **hmap}
                    options = [{"height": None, "label": f"Best ({dl._tag(best)})", "size": None}]
                    options += [{"height": h, "label": dl._tag(h), "size": None}
                                for h in sorted(hmap, reverse=True) if h < best]
                    dl_url = hmap[best]
                else:
                    info = await asyncio.to_thread(dl.fetch_info, m3u8, self.cfg, ref)
                    dl_url = m3u8
            except Exception as e_hls:
                if not mp4s:
                    raise
                log.info("xHamster HLS fetch failed (%s) — falling back to direct MP4s", dl.clean_error(e_hls))

        if info is None and mp4s:
            best = max(mp4s)
            dl_url = mp4s[best]
            urls = {None: dl_url, **mp4s}
            options = [{"height": None, "label": f"Best ({dl._tag(best)})", "size": None}]
            options += [{"height": h, "label": dl._tag(h), "size": None}
                        for h in sorted(mp4s, reverse=True) if h < best]
            info = {"formats": [{"height": h, "vcodec": "h264", "acodec": "aac"} for h in mp4s]}

        if info is None or not dl_url:
            raise RuntimeError("no playable xHamster stream found")

        info.update(
            title=res.get("title") or info.get("title"),
            uploader=res.get("uploader") or info.get("uploader"),
            duration=res.get("duration") or info.get("duration"),
            extractor_key="XHamsterFallback", id=res.get("id") or info.get("id"), webpage_url=url,
        )
        return info, dl_url, ref, urls, options

    # ------------------------------------------------------------ button presses
    async def on_callback(self, event: events.CallbackQuery.Event) -> None:
        parts = event.data.decode(errors="ignore").split(":")
        if len(parts) < 2:
            return
        kind, token = parts[0], parts[1]
        uid = event.sender_id
        if not self.is_allowed(uid):
            await event.answer(self.tr("not_allowed", uid=uid), alert=True)
            return
        self._lang_var.set(self.user_lang(uid))

        if kind in ("m", "s", "ad"):
            await self._on_menu(event, parts, uid)
            return

        if kind == "x":
            job = self.jobs.get(token)
            pend = self.pending.get(token)
            owner = job.user_id if job else (pend.user_id if pend else None)
            if owner is None:
                await event.answer(self.tr("expired"), alert=True)
            elif owner != uid and not self.is_admin(uid):
                await event.answer(self.tr("not_yours"), alert=True)
            elif job:
                job.cancel.set()
                if job.task:
                    job.task.cancel()
                await event.answer()
            else:
                self.pending.pop(token, None)
                await event.answer()
                await event.edit(self.tr("cancelled"))
            return

        if kind not in ("v", "a", "act", "doc"):
            return
        pend = self.pending.get(token)
        if not pend:
            await event.answer(self.tr("expired"), alert=True)
            return
        if pend.user_id != uid:
            await event.answer(self.tr("not_yours"), alert=True)
            return

        if kind == "act":
            sub = parts[2] if len(parts) > 2 else ""
            await event.answer()
            if sub == "dl":
                await self._show_quality_menu(event, token, pend)
            elif sub == "stream":
                await self._show_stream_links(event, token, pend)
            return

        if kind == "doc":
            del self.pending[token]
            await event.answer()
            msg = await event.get_message()
            self._start_file_job(token, pend, msg)
            return

        del self.pending[token]
        mode = "audio" if kind == "a" else "video"
        height = None
        if kind == "v" and len(parts) > 2 and parts[2].isdigit():
            height = int(parts[2])

        await event.answer()
        msg = await event.get_message()
        self._start_job(token, pend, mode, height, msg)

    # ------------------------------------------------------------ menu navigation
    async def _on_menu(self, event, parts: list[str], uid: int) -> None:
        kind, action = parts[0], parts[1]
        arg = parts[2] if len(parts) > 2 else None
        is_admin = self.is_admin(uid)

        if kind == "s":  # settings changes
            lang, pref = self.db.get_settings(uid)
            toast = None
            if action == "lang" and arg in ("hi", "en"):
                self.db.set_setting(uid, "lang", arg)
                lang = arg
                self._lang_var.set(arg)
                toast = self.tr("saved")
            elif action == "pref" and arg in ui.PREFS:
                self.db.set_setting(uid, "pref", arg)
                pref = arg
                toast = self.tr("saved")
            await event.answer(toast or "")
            text, rows = ui.settings_screen(self.tr, lang or self.cfg.lang, pref)
            await self._edit(event, text, rows)
            return

        if kind == "ad":  # admin panel
            if not is_admin:
                await event.answer(self.tr("admin_only"), alert=True)
                return
            await event.answer()
            if action == "main":
                await self._edit(event, *ui.admin_screen(self.tr))
            elif action == "stats":
                await self._edit(event, *ui.admin_sub(self.tr, self._admin_stats_text()))
            elif action == "debug":
                await self._edit(event, *ui.admin_sub(self.tr, self.tr("admin_debug")))
            elif action == "probe":
                await self._edit(event, *ui.admin_sub(self.tr, self.tr("admin_probe")))
            elif action == "banner":
                await self._edit(event, *ui.admin_sub(self.tr, self.tr("admin_banner")))
            elif action == "pic":
                await self._edit(event, *ui.admin_sub(self.tr, self.tr("admin_pic")))
            elif action == "update":
                await self._edit(event, *ui.admin_sub(self.tr, self.tr("admin_updating")))
                text = await self._do_update()
                await self._edit(event, *ui.admin_sub(self.tr, text))
            return

        # kind == "m": main navigation
        await event.answer()
        if action == "main":
            sender = await event.get_sender()
            name = html.escape(getattr(sender, "first_name", "") or "friend")
            text, rows = ui.main_menu(self.tr, name, is_admin)
        elif action == "how":
            text, rows = ui.how_screen(self.tr, self.cfg.max_file_mb)
        elif action == "help":
            text, rows = ui.help_screen(self.tr, self.cfg.max_file_mb)
        elif action == "sites":
            text, rows = ui.sites_screen(self.tr)
        elif action == "settings":
            lang, pref = self.db.get_settings(uid)
            text, rows = ui.settings_screen(self.tr, lang or self.cfg.lang, pref)
        elif action == "stats":
            today, total = self.db.user_stats(uid)
            text, rows = ui.stats_screen(self.tr, today, total, self.cfg.daily_limit)
        elif action == "admin" and is_admin:
            text, rows = ui.admin_screen(self.tr)
        else:
            return
        await self._edit(event, text, rows)

    async def _do_update(self) -> str:
        """Update yt-dlp; returns a status text. Restarts the process when idle if it changed."""
        try:
            changed, old, new = await update_ytdlp()
        except Exception as e:
            return f"❌ Update failed:\n<code>{html.escape(str(e))}</code>"
        if not changed:
            return f"✅ Already on the latest version ({html.escape(new)})."
        asyncio.create_task(self._restart_when_idle())
        return f"✅ Updated {html.escape(old)} → {html.escape(new)}.\nRestarting when idle…"

    # ------------------------------------------------------------ the actual work
    async def run_job(self, token: str, pend: Pending, mode: str, height, msg, cancel) -> None:
        cfg = self.cfg
        loop = asyncio.get_running_loop()
        cancel_btn = [[Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())]]
        editor = ProgressEditor(msg, loop, cancel_btn)
        workdir = cfg.download_dir / token
        key = f"{pend.meta['key']}:{mode}:{height or 'best'}"

        try:
            # 1) cache hit → instant resend, no download
            cached = self.db.cache_get(key)
            if cached:
                try:
                    await self.client.send_file(
                        pend.chat_id, cached, caption=self._caption(pend), reply_to=pend.reply_to
                    )
                    self.db.add_usage(pend.user_id)
                    await msg.delete()
                    return
                except Exception as e:
                    log.info("stale cache entry %s (%s) — re-downloading", key, e)
                    self.db.cache_delete(key)

            # 2) download (limited by semaphore)
            if self.sem.locked():
                await editor.force(self.tr("queued"))
            else:
                await editor.force(self.tr("downloading", bar=bar(0), pct=0, speed="–", eta="–"))

            def on_progress(kind: str, pct: float, speed, eta) -> None:  # runs in worker thread
                if kind == "pp":
                    editor.push(self.tr("processing"), force=True)
                else:
                    editor.push(self.tr(
                        "downloading", bar=bar(pct), pct=int(pct),
                        speed=(fmt_size(speed) + "/s") if speed else "–", eta=fmt_dur(eta),
                    ))

            t_dl = time.monotonic()
            async with self.sem:
                workdir.mkdir(parents=True, exist_ok=True)
                urls = pend.meta.get("urls") or {}
                res = await asyncio.to_thread(
                    dl.download, urls.get(height, pend.url) if urls else pend.url, mode,
                    None if urls else height, workdir, cfg, cancel, on_progress, pend.referer,
                )

            dl_secs = max(time.monotonic() - t_dl, 0.001)
            log.info("download: %s in %.1fs (%s/s)", fmt_size(res.size), dl_secs, fmt_size(res.size / dl_secs))

            if res.size > self.max_bytes:
                raise dl.TooBig()

            # 3) upload via MTProto (up to ~2 GB)
            await editor.force(self.tr("uploading", bar=bar(0), pct=0))

            def up_cb(sent: int, total: int) -> None:
                pct = sent / total * 100 if total else 0
                editor.push(self.tr("uploading", bar=bar(pct), pct=int(pct)))

            as_audio = mode == "audio" or res.width == 0
            if as_audio:
                attrs = [DocumentAttributeAudio(
                    duration=int(res.duration), title=res.title[:60],
                    performer=(pend.meta["uploader"] if pend.meta["uploader"] != "–" else None),
                )]
            else:
                attrs = [DocumentAttributeVideo(
                    duration=int(res.duration), w=res.width, h=res.height, supports_streaming=True
                )]

            t_up = time.monotonic()
            sent = await self.client.send_file(
                pend.chat_id, str(res.path),
                caption=self._caption(pend),
                thumb=str(res.thumb) if res.thumb else None,
                attributes=attrs,
                supports_streaming=not as_audio,
                force_document=False,
                reply_to=pend.reply_to,
                progress_callback=up_cb,
            )

            up_secs = max(time.monotonic() - t_up, 0.001)
            log.info("upload: %s in %.1fs (%s/s)", fmt_size(res.size), up_secs, fmt_size(res.size / up_secs))

            # 4) remember the Telegram file_id so the same video is instant next time
            try:
                self.db.cache_put(key, tl_utils.pack_bot_file_id(sent.media))
            except Exception as e:
                log.debug("cache store failed: %s", e)

            self.db.add_usage(pend.user_id)
            await msg.delete()

        except (asyncio.CancelledError, dl.Cancelled):
            await self._safe_edit(msg, self.tr("cancelled"))
        except dl.TooBig:
            await self._safe_edit(msg, self.tr("too_big", max_mb=cfg.max_file_mb))
        except Exception as e:
            log.exception("job %s failed", token)
            await self._safe_edit(msg, self.tr("dl_failed", err=html.escape(dl.clean_error(e))))
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            self.jobs.pop(token, None)

    async def run_file_job(self, token: str, pend: Pending, msg, cancel) -> None:
        cfg = self.cfg
        loop = asyncio.get_running_loop()
        cancel_btn = [[Button.inline(self.tr("btn_cancel"), data=f"x:{token}".encode())]]
        editor = ProgressEditor(msg, loop, cancel_btn)
        workdir = cfg.download_dir / token
        key = f"{pend.meta['key']}:doc"

        try:
            cached = self.db.cache_get(key)
            if cached:
                try:
                    await self.client.send_file(
                        pend.chat_id, cached, caption=self._caption(pend),
                        force_document=True, reply_to=pend.reply_to,
                    )
                    self.db.add_usage(pend.user_id)
                    await msg.delete()
                    return
                except Exception as e:
                    log.info("stale file cache entry %s (%s) — re-downloading", key, e)
                    self.db.cache_delete(key)

            if self.sem.locked():
                await editor.force(self.tr("queued"))
            else:
                await editor.force(self.tr("downloading", bar=bar(0), pct=0, speed="–", eta="–"))

            def on_progress(kind: str, pct: float, speed, eta) -> None:
                editor.push(self.tr(
                    "downloading", bar=bar(pct), pct=int(pct),
                    speed=(fmt_size(speed) + "/s") if speed else "–", eta=fmt_dur(eta),
                ))

            async with self.sem:
                workdir.mkdir(parents=True, exist_ok=True)
                res = await asyncio.to_thread(
                    direct_dl.download_file, pend.url, pend.meta["filename"],
                    workdir, cfg, cancel, on_progress, pend.referer,
                )

            if res.size > self.max_bytes:
                raise dl.TooBig()

            await editor.force(self.tr("uploading", bar=bar(0), pct=0))

            def up_cb(sent: int, total: int) -> None:
                pct = sent / total * 100 if total else 0
                editor.push(self.tr("uploading", bar=bar(pct), pct=int(pct)))

            sent = await self.client.send_file(
                pend.chat_id, str(res.path),
                caption=self._caption(pend),
                force_document=True,
                reply_to=pend.reply_to,
                progress_callback=up_cb,
            )

            try:
                self.db.cache_put(key, tl_utils.pack_bot_file_id(sent.media))
            except Exception as e:
                log.debug("file cache store failed: %s", e)

            self.db.add_usage(pend.user_id)
            await msg.delete()

        except (asyncio.CancelledError, dl.Cancelled):
            await self._safe_edit(msg, self.tr("cancelled"))
        except dl.TooBig:
            await self._safe_edit(msg, self.tr("too_big", max_mb=cfg.max_file_mb))
        except Exception as e:
            log.exception("file job %s failed", token)
            await self._safe_edit(msg, self.tr("dl_failed", err=html.escape(dl.clean_error(e))))
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            self.jobs.pop(token, None)

    @staticmethod
    async def _safe_edit(msg, text: str) -> None:
        try:
            await msg.edit(text, buttons=None)
        except Exception:
            pass
