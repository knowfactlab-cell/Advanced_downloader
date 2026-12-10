"""All user-facing text. Add a new language by adding another dict.
Messages use HTML parse mode; dynamic values must be html-escaped by the caller."""

STRINGS = {
    "hi": {
        # ---- menu / screens
        "welcome": (
            "👋 <b>Namaste, {name}!</b>\n\n"
            "🎬 <b>Advanced Video Downloader</b>\n"
            "Kisi bhi link se video ya MP3 download karo — seedha Telegram par.\n\n"
            "✨ <b>Khaas baatein</b>\n"
            "• 1000+ sites (YouTube, Instagram, TikTok, X, Facebook…)\n"
            "• HD / 2K / 4K quality ka option\n"
            "• 🎵 MP3 audio\n"
            "• 2 GB tak ki files\n"
            "• Live progress aur cancel button\n\n"
            "📎 <b>Bas link bhejo</b> — baaki main sambhal lunga 👇"
        ),
        "how": (
            "📥 <b>Download kaise karein</b>\n\n"
            "1️⃣ Video ka link yahan bhejo\n"
            "     <i>(groups mein: <code>/dl link</code>)</i>\n"
            "2️⃣ Quality chuno ya 🎵 MP3\n"
            "3️⃣ Progress dekho — file ready hote hi mil jaayegi\n\n"
            "💡 <b>Tips</b>\n"
            "• ⚙️ Settings mein <i>Download mode</i> set karo, to har baar quality poochni nahi padegi\n"
            "• Site Referer maange to: <code>link ref=https://site.com/page</code>\n"
            "• Seedha <code>.m3u8</code> / <code>.mpd</code> stream link bhi chalta hai\n"
            "• Max file size: <b>{max_mb} MB</b>"
        ),
        "help": (
            "❓ <b>Help</b>\n\n"
            "<b>Commands</b>\n"
            "/start — main menu\n"
            "/settings — language aur download mode\n"
            "/mystats — aapke downloads\n"
            "/sites — supported sites\n"
            "/dl &lt;link&gt; — link download karo (groups mein)\n\n"
            "<b>Problem aaye to</b>\n"
            "• Link seedha video page ka ho, search ya playlist ka nahi\n"
            "• Private ya login-wali videos support nahi hain\n"
            "• DRM-protected videos (Netflix, Prime waghera) download nahi ho sakti\n\n"
            "ℹ️ Max file size: <b>{max_mb} MB</b>"
        ),
        "sites": (
            "🌐 <b>Supported sites</b>\n\n"
            "▫️ YouTube (videos, Shorts)\n"
            "▫️ Instagram (Reels, posts)\n"
            "▫️ TikTok, Douyin\n"
            "▫️ Facebook, X (Twitter)\n"
            "▫️ Reddit, Vimeo, Dailymotion\n"
            "▫️ Twitch clips, SoundCloud\n"
            "▫️ RedNote (Xiaohongshu) aur <b>1000+</b> aur sites\n"
            "▫️ Seedha <code>.m3u8</code> / <code>.mpd</code> stream links\n\n"
            "⚠️ Kuch sites login/cookies maangti hain, aur DRM-protected content support nahi hai."
        ),
        "settings": (
            "⚙️ <b>Settings</b>\n\n"
            "🌐 Language: <b>{language}</b>\n"
            "🎞 Download mode: <b>{mode}</b>\n\n"
            "<i>«Har baar poocho» mein har link par quality menu aata hai. "
            "Koi aur mode chunoge to bot seedha download shuru kar dega.</i>"
        ),
        "stats_user": (
            "📊 <b>Aapke stats</b>\n\n"
            "⬇️ Aaj ke downloads: <b>{today}</b>\n"
            "📦 Kul downloads: <b>{total}</b>\n"
            "🎯 Daily limit: <b>{limit}</b>"
        ),
        "unlimited": "unlimited",
        "admin_title": "🛠 <b>Admin panel</b>\n\nNeeche se option chuno 👇",
        "admin_debug": "🔬 <b>Debug</b>\n\nKisi link ka yt-dlp verbose log dekhne ke liye bhejo:\n<code>/debug https://link</code>",
        "admin_probe": "🌐 <b>Probe</b>\n\nPage ka status/block check karne ke liye bhejo:\n<code>/probe https://link</code>",
        "admin_only": "Sirf admin ke liye.",
        "admin_updating": "🔄 yt-dlp update ho raha hai…",
        "saved": "✅ Save ho gaya",
        "pref_ask": "❓ Har baar poocho",
        "pref_best": "🏆 Best quality",
        "pref_mp3": "🎵 MP3",
        # ---- buttons
        "btn_how": "📥 Kaise download karein",
        "btn_sites": "🌐 Supported sites",
        "btn_settings": "⚙️ Settings",
        "btn_stats": "📊 Mere stats",
        "btn_help": "❓ Help",
        "btn_admin": "🛠 Admin panel",
        "btn_back": "⬅️ Wapas",
        "btn_menu": "🏠 Menu",
        "btn_a_stats": "📊 Bot stats",
        "btn_a_update": "🔄 yt-dlp update",
        "btn_a_debug": "🔬 Debug",
        "btn_a_probe": "🌐 Probe",
        "btn_a_banner": "🖼 Banner",
        "btn_a_pic": "🤳 Profile pic",
        "admin_banner": "🖼 <b>Welcome banner</b>\n\nPhoto bhejo (compress, file nahi) aur caption mein likho:\n<code>/setbanner</code>\nHatane ke liye: <code>/setbanner clear</code>",
        "admin_pic": "🤳 <b>Bot profile photo</b>\n\nPhoto bhejo aur caption mein likho:\n<code>/setpic</code>\nBina photo ke <code>/setpic</code> bhejoge to default logo lagega.",
        "banner_saved": "✅ Welcome banner set ho gaya. /start se dekho.",
        "banner_cleared": "🗑 Banner hata diya.",
        "banner_need_photo": "📷 Photo ke saath <code>/setbanner</code> likho (photo ko <b>compress</b> karke bhejo, file ki tarah nahi).",
        "pic_uploading": "🤳 Profile photo upload ho rahi hai…",
        "pic_ok": "✅ Bot ki profile photo badal gayi. (Telegram mein dikhne mein thodi der lag sakti hai.)",
        "pic_fail": "❌ Profile photo set nahi hui: <code>{err}</code>",
        "pic_no_default": "📷 Photo ke saath <code>/setpic</code> likho.",
        "btn_audio": "🎵 MP3",
        "btn_cancel": "✖️ Cancel",
        # ---- download flow
        "not_allowed": "⛔ Aapko is bot ko use karne ki permission nahi hai.\nAapki ID: <code>{uid}</code>",
        "daily_limit": "⛔ Aaj ki limit ({n} downloads) khatam ho gayi. Kal phir try karo.",
        "no_link": "🔗 Mujhe koi valid link nahi mila. <code>https://...</code> wala link bhejo.",
        "fetching": "🔎 Link check kar raha hoon…",
        "fetch_failed": "❌ Is link se video nahi mil paya.\n<code>{err}</code>",
        "live": "📡 Live streams support nahi hain. Stream khatam hone ke baad try karo.",
        "too_long": "⏱ Ye video bahut lamba hai (max {max_min} min).",
        "choose": "🎬 <b>{title}</b>\n👤 {uploader}\n⏱ {dur}\n\nQuality chuno 👇",
        "queued": "⏳ Queue mein hoon, thodi der ruko…",
        "downloading": "⬇️ <b>Download ho raha hai…</b>\n{bar} {pct}%\n⚡ {speed} • ⏳ {eta}",
        "processing": "⚙️ Process ho raha hai…",
        "uploading": "⬆️ <b>Upload ho raha hai…</b>\n{bar} {pct}%",
        "too_big": "❌ File Telegram ki limit ({max_mb} MB) se badi hai. Kam quality chuno ya 🎵 MP3 try karo.",
        "dl_failed": "❌ Download fail ho gaya.\n<code>{err}</code>",
        "cancelled": "🛑 Cancel kar diya.",
        "expired": "⌛ Ye request purani ho gayi. Link dobara bhejo.",
        "not_yours": "Ye request aapki nahi hai.",
    },
    "en": {
        "welcome": (
            "👋 <b>Hello, {name}!</b>\n\n"
            "🎬 <b>Advanced Video Downloader</b>\n"
            "Download video or MP3 from any link — straight to Telegram.\n\n"
            "✨ <b>Highlights</b>\n"
            "• 1000+ sites (YouTube, Instagram, TikTok, X, Facebook…)\n"
            "• HD / 2K / 4K quality options\n"
            "• 🎵 MP3 audio\n"
            "• Files up to 2 GB\n"
            "• Live progress and a cancel button\n\n"
            "📎 <b>Just send a link</b> — I'll handle the rest 👇"
        ),
        "how": (
            "📥 <b>How to download</b>\n\n"
            "1️⃣ Send the video link here\n"
            "     <i>(in groups: <code>/dl link</code>)</i>\n"
            "2️⃣ Pick a quality or 🎵 MP3\n"
            "3️⃣ Watch the progress — the file arrives when it's ready\n\n"
            "💡 <b>Tips</b>\n"
            "• Set a <i>Download mode</i> in ⚙️ Settings to skip the quality menu\n"
            "• If a site needs a Referer: <code>link ref=https://site.com/page</code>\n"
            "• Direct <code>.m3u8</code> / <code>.mpd</code> stream links work too\n"
            "• Max file size: <b>{max_mb} MB</b>"
        ),
        "help": (
            "❓ <b>Help</b>\n\n"
            "<b>Commands</b>\n"
            "/start — main menu\n"
            "/settings — language and download mode\n"
            "/mystats — your downloads\n"
            "/sites — supported sites\n"
            "/dl &lt;link&gt; — download a link (for groups)\n\n"
            "<b>If something fails</b>\n"
            "• Use a direct video page link, not a search or playlist\n"
            "• Private or login-only videos aren't supported\n"
            "• DRM-protected videos (Netflix, Prime, etc.) can't be downloaded\n\n"
            "ℹ️ Max file size: <b>{max_mb} MB</b>"
        ),
        "sites": (
            "🌐 <b>Supported sites</b>\n\n"
            "▫️ YouTube (videos, Shorts)\n"
            "▫️ Instagram (Reels, posts)\n"
            "▫️ TikTok, Douyin\n"
            "▫️ Facebook, X (Twitter)\n"
            "▫️ Reddit, Vimeo, Dailymotion\n"
            "▫️ Twitch clips, SoundCloud\n"
            "▫️ RedNote (Xiaohongshu) and <b>1000+</b> more\n"
            "▫️ Direct <code>.m3u8</code> / <code>.mpd</code> stream links\n\n"
            "⚠️ Some sites need login/cookies, and DRM-protected content isn't supported."
        ),
        "settings": (
            "⚙️ <b>Settings</b>\n\n"
            "🌐 Language: <b>{language}</b>\n"
            "🎞 Download mode: <b>{mode}</b>\n\n"
            "<i>With «Ask every time» you get a quality menu for each link. "
            "Any other mode starts the download immediately.</i>"
        ),
        "stats_user": (
            "📊 <b>Your stats</b>\n\n"
            "⬇️ Downloads today: <b>{today}</b>\n"
            "📦 Total downloads: <b>{total}</b>\n"
            "🎯 Daily limit: <b>{limit}</b>"
        ),
        "unlimited": "unlimited",
        "admin_title": "🛠 <b>Admin panel</b>\n\nPick an option 👇",
        "admin_debug": "🔬 <b>Debug</b>\n\nTo see yt-dlp's verbose log for a link, send:\n<code>/debug https://link</code>",
        "admin_probe": "🌐 <b>Probe</b>\n\nTo check a page's status/blocking, send:\n<code>/probe https://link</code>",
        "admin_only": "Admins only.",
        "admin_updating": "🔄 Updating yt-dlp…",
        "saved": "✅ Saved",
        "pref_ask": "❓ Ask every time",
        "pref_best": "🏆 Best quality",
        "pref_mp3": "🎵 MP3",
        "btn_how": "📥 How to download",
        "btn_sites": "🌐 Supported sites",
        "btn_settings": "⚙️ Settings",
        "btn_stats": "📊 My stats",
        "btn_help": "❓ Help",
        "btn_admin": "🛠 Admin panel",
        "btn_back": "⬅️ Back",
        "btn_menu": "🏠 Menu",
        "btn_a_stats": "📊 Bot stats",
        "btn_a_update": "🔄 Update yt-dlp",
        "btn_a_debug": "🔬 Debug",
        "btn_a_probe": "🌐 Probe",
        "btn_a_banner": "🖼 Banner",
        "btn_a_pic": "🤳 Profile pic",
        "admin_banner": "🖼 <b>Welcome banner</b>\n\nSend a photo (compressed, not as a file) with the caption:\n<code>/setbanner</code>\nTo remove it: <code>/setbanner clear</code>",
        "admin_pic": "🤳 <b>Bot profile photo</b>\n\nSend a photo with the caption:\n<code>/setpic</code>\nSending <code>/setpic</code> without a photo applies the default logo.",
        "banner_saved": "✅ Welcome banner saved. Check it with /start.",
        "banner_cleared": "🗑 Banner removed.",
        "banner_need_photo": "📷 Send a photo with the caption <code>/setbanner</code> (as a <b>compressed photo</b>, not a file).",
        "pic_uploading": "🤳 Uploading profile photo…",
        "pic_ok": "✅ Bot profile photo updated. (It may take a moment to show up in Telegram.)",
        "pic_fail": "❌ Couldn't set the profile photo: <code>{err}</code>",
        "pic_no_default": "📷 Send a photo with the caption <code>/setpic</code>.",
        "btn_audio": "🎵 MP3",
        "btn_cancel": "✖️ Cancel",
        "not_allowed": "⛔ You're not allowed to use this bot.\nYour ID: <code>{uid}</code>",
        "daily_limit": "⛔ Daily limit reached ({n} downloads). Try again tomorrow.",
        "no_link": "🔗 I couldn't find a valid link. Send a <code>https://...</code> URL.",
        "fetching": "🔎 Checking the link…",
        "fetch_failed": "❌ Couldn't get a video from this link.\n<code>{err}</code>",
        "live": "📡 Live streams aren't supported. Try again after it ends.",
        "too_long": "⏱ This video is too long (max {max_min} min).",
        "choose": "🎬 <b>{title}</b>\n👤 {uploader}\n⏱ {dur}\n\nPick a quality 👇",
        "queued": "⏳ Queued, please wait…",
        "downloading": "⬇️ <b>Downloading…</b>\n{bar} {pct}%\n⚡ {speed} • ⏳ {eta}",
        "processing": "⚙️ Processing…",
        "uploading": "⬆️ <b>Uploading…</b>\n{bar} {pct}%",
        "too_big": "❌ File exceeds Telegram's limit ({max_mb} MB). Pick a lower quality or 🎵 MP3.",
        "dl_failed": "❌ Download failed.\n<code>{err}</code>",
        "cancelled": "🛑 Cancelled.",
        "expired": "⌛ This request expired. Send the link again.",
        "not_yours": "This request isn't yours.",
    },
}

LANG_NAMES = {"hi": "🇮🇳 Hinglish", "en": "🇬🇧 English"}


def t(lang: str, key: str, **kw) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    text = table.get(key) or STRINGS["en"].get(key, key)
    return text.format(**kw) if kw else text
