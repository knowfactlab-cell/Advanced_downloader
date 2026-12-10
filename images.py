"""Image helpers: square JPEG for profile photos + Telegram Bot API upload."""
from __future__ import annotations

import io
import json


def to_square_jpeg(data: bytes, size: int = 640) -> bytes:
    """Centre-crop to a square JPEG (needs Pillow; returns the input unchanged if unavailable)."""
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data)).convert("RGB")
        w, h = im.size
        s = min(w, h)
        left, top = (w - s) // 2, (h - s) // 2
        im = im.crop((left, top, left + s, top + s)).resize((size, size))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=92)
        return out.getvalue()
    except Exception:
        return data


def set_profile_photo(token: str, jpeg: bytes) -> tuple[bool, str]:
    """Bot API setMyProfilePhoto. Returns (ok, description). Never echoes the token."""
    import requests

    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/setMyProfilePhoto",
            data={"photo": json.dumps({"type": "static", "photo": "attach://pic"})},
            files={"pic": ("pic.jpg", jpeg, "image/jpeg")},
            timeout=60,
        )
        j = r.json()
    except Exception as e:  # network / non-JSON
        return False, type(e).__name__
    return bool(j.get("ok")), str(j.get("description") or "")[:200]
