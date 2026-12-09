"""All user-facing text. Add a new language by adding another dict.
Messages use HTML parse mode; dynamic values must be html-escaped by the caller."""

STRINGS = {
    "hi": {
        "start": (
            "👋 <b>Namaste!</b>\n\nMujhe koi bhi video ka link bhejo (YouTube, Instagram, TikTok, "
            "Twitter/X, Facebook, Reddit aur 1000+ sites), main download karke yahin bhej dunga.\n\n"
            "Group mein use karne ke liye: <code>/dl link</code>\n/help — poori jaankari"
        ),
        "help": (
            "<b>Kaise use karein</b>\n"
            "1️⃣ Video ka link bhejo\n"
            "2️⃣ Quality ya 🎵 MP3 chuno\n"
            "3️⃣ Bot video bhej dega\n\n"
            "<b>Commands</b>\n"
            "/dl &lt;link&gt; — link download karo (groups mein)\n"
            "Site Referer maange to: <code>link ref=https://site.com/page</code>\n"
            "/help — ye message\n\n"
            "ℹ️ Max file size: {max_mb} MB"
        ),
        "not_allowed": "⛔ Aapko is bot ko use karne ki permission nahi hai.\nAapki ID: <code>{uid}</code>",
        "daily_limit": "⛔ Aaj ki limit ({n} downloads) khatam ho gayi. Kal phir try karo.",
        "no_link": "🔗 Mujhe koi valid link nahi mila. <code>https://...</code> wala link bhejo.",
        "fetching": "🔎 Link check kar raha hoon…",
        "fetch_failed": "❌ Is link se video nahi mil paya.\n<code>{err}</code>",
        "live": "📡 Live streams support nahi hain. Stream khatam hone ke baad try karo.",
        "too_long": "⏱ Ye video bahut lamba hai (max {max_min} min).",
        "choose": "🎬 <b>{title}</b>\n👤 {uploader}\n⏱ {dur}\n\nQuality chuno 👇",
        "btn_audio": "🎵 MP3",
        "btn_cancel": "✖️ Cancel",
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
        "start": (
            "👋 <b>Hello!</b>\n\nSend me any video link (YouTube, Instagram, TikTok, Twitter/X, "
            "Facebook, Reddit and 1000+ sites) and I'll download it and send it here.\n\n"
            "In groups use: <code>/dl link</code>\n/help — details"
        ),
        "help": (
            "<b>How to use</b>\n"
            "1️⃣ Send a video link\n"
            "2️⃣ Pick a quality or 🎵 MP3\n"
            "3️⃣ The bot sends the file\n\n"
            "<b>Commands</b>\n"
            "/dl &lt;link&gt; — download a link (for groups)\n"
            "If a site needs a Referer: <code>link ref=https://site.com/page</code>\n"
            "/help — this message\n\n"
            "ℹ️ Max file size: {max_mb} MB"
        ),
        "not_allowed": "⛔ You're not allowed to use this bot.\nYour ID: <code>{uid}</code>",
        "daily_limit": "⛔ Daily limit reached ({n} downloads). Try again tomorrow.",
        "no_link": "🔗 I couldn't find a valid link. Send a <code>https://...</code> URL.",
        "fetching": "🔎 Checking the link…",
        "fetch_failed": "❌ Couldn't get a video from this link.\n<code>{err}</code>",
        "live": "📡 Live streams aren't supported. Try again after it ends.",
        "too_long": "⏱ This video is too long (max {max_min} min).",
        "choose": "🎬 <b>{title}</b>\n👤 {uploader}\n⏱ {dur}\n\nPick a quality 👇",
        "btn_audio": "🎵 MP3",
        "btn_cancel": "✖️ Cancel",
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


def t(lang: str, key: str, **kw) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    text = table.get(key) or STRINGS["en"].get(key, key)
    return text.format(**kw) if kw else text
