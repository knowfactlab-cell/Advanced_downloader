# Telegram Video Downloader Bot

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/knowfactlab-cell/Advanced_downloader/blob/main/colab_deploy.ipynb)

☝️ Button dabao → Colab mein notebook khulega → cells upar se neeche run karo (Secrets mein `API_ID`, `API_HASH`, `BOT_TOKEN` daal dena).

**Purana bot Colab mein chal raha ho?** Ye use karo (background mein chalta hai, environment form mein bharte ho):

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/knowfactlab-cell/Advanced_downloader/blob/main/colab_background.ipynb)

Kisi bhi site (YouTube, Instagram, TikTok, X, Facebook, Reddit… 1000+ via yt-dlp) ka link bhejo, bot video ya MP3 Telegram par bhej deta hai.

## Features
- **Admin se hi branding**: `/setpic` (bot ki profile photo) aur `/setbanner` (welcome banner) — photo bhejo aur caption mein command likho
- **Professional menu** (`/start`): download guide, supported sites, settings, my stats, help, GitHub, aur admin panel
- **Settings**: language (Hinglish/English) aur *Download mode* (har baar poocho / Best / 1080p / 720p / 480p / 360p / MP3). Mode set karne par bot bina quality menu ke seedha download karta hai
- Telegram ka blue **Menu** button commands ke saath
- Quality buttons (Best / 1080p / 720p / 480p / 360p) + 🎵 MP3, estimated size ke saath
- **2 GB tak upload** (MTProto/Telethon use hota hai, 50 MB wali Bot API limit nahi)
- Live progress bar (download + upload) aur ✖️ Cancel button
- **Cache**: same video dobara maango to turant mil jaati hai (Telegram file_id se, dobara download nahi)
- Access control: `ALLOWED_IDS` whitelist, `ADMIN_IDS`, daily limit, max duration
- Admin commands: `/stats`, `/update` + yt-dlp har 24 ghante auto-update
- Queue (`MAX_CONCURRENT`), temp files auto-delete
- Hinglish / English messages (`BOT_LANG`)
- Docker ready (ffmpeg + Deno included)

## Setup
1. **BotFather** se bot banao, token lo.
2. https://my.telegram.org → *API development tools* se `API_ID` aur `API_HASH` lo.
3. `cp .env.example .env` aur values bharo (apni ID `ADMIN_IDS` mein daalo, ID @userinfobot se milti hai).

### Google Colab (sabse aasan, free)
Upar wala **Open in Colab** button dabao aur cells run karo. Colab session temporary hota hai (idle/~12h baad band), to 24/7 ke liye Docker/VPS use karo.

### Docker (recommended)
```bash
docker compose up -d --build
docker compose logs -f
```

### Bina Docker ke
```bash
sudo apt install ffmpeg          # + Deno (https://deno.com) YouTube ke liye
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Files
| File | Kaam |
|---|---|
| `main.py` | entry point |
| `bot.py` | handlers, buttons, job flow, cache |
| `downloader.py` | yt-dlp: info, quality options, download, ffmpeg |
| `db.py` | SQLite (users, usage, cache) |
| `config.py` / `.env` | settings |
| `strings.py` | saare messages (nayi language yahin add karo) |
| `ui.py` | menu screens aur buttons |
| `updater.py` | yt-dlp auto-update |
| `colab_deploy.ipynb` | Colab one-click deploy notebook |
| `colab_background.ipynb` | Colab notebook: background run + environment form |
| `setup_github.sh` | GitHub repo banane + push ka script |

## Tips
- **YouTube**: yt-dlp ko ek JS runtime (Deno) chahiye; Docker image mein already hai. "Sign in to confirm you're not a bot" aaye to browser se `cookies.txt` export karke `COOKIES_FILE` set karo.
- Instagram/age-restricted/private content ke liye bhi cookies chahiye.
- `/update` ya auto-update Docker container ke andar hota hai; permanent update ke liye `docker compose build --pull`.
- Telegram bots ki limit ~2 GB hai (4 GB sirf Premium *user accounts* ke liye).
- Sirf wahi content download karo jiska aapko haq ho; site ToS aur local law aapki zimmedari hai.

## xHamster fallback
Agar yt-dlp xHamster par fail ho, bot `unofficial-api-for-xhamster` (EchterAlsFake) se stream ka address nikaalta hai aur download phir bhi normal pipeline se hota hai. Ye library **AGPLv3** hai: agar aap bot ko public chalate ho, to apne project ko bhi AGPLv3 ke saath open-source rakhna padega (ya library ke author se commercial license lo). Fallback nahi chahiye to `requirements.txt` se wo line hata do.

## Credits
Idea aur features in open-source projects se inspired: ssebastianoo/yt-dlp-telegram, tgbot-collection/ytdlbot, nonoo/yt-dlp-telegram-bot. Code naya likha gaya hai.
