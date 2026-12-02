# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 💬 Telegram: @Sarkar_owner1k (https://t.me/Sarkar_owner1k)
# 📅 Copyright © 2026 – All Rights Reserved
#
# 📖 License:
# This source code is open for educational and non-commercial use ONLY.
# You are required to retain this credit in all copies or substantial portions of this file.
# Commercial use, redistribution, or removal of this notice is strictly prohibited
# without prior written permission from the author.
#
# ❤️ Made with dedication and love by @Sarkar_owner1k | Simple-Boy-1k
# -----------------------------------------------

import os
from io import BytesIO

import aiohttp
from PIL import Image

import config

FALLBACK_THUMB = getattr(
    config,
    "YOUTUBE_IMG_URL",
    getattr(config, "STREAM_IMG_URL", None),
)

_SOURCES = ("maxresdefault", "sddefault", "hqdefault", "mqdefault")
_MIN_WIDTH = 300
_BAR_LIMIT = 24


def _trim_bars(image: Image.Image):
    width, height = image.size
    bar = int(height * 0.125)
    if bar < 1:
        return image, False
    top = image.crop((0, 0, width, bar)).convert("L").getextrema()[1]
    bottom = image.crop((0, height - bar, width, height)).convert("L").getextrema()[1]
    if top < _BAR_LIMIT and bottom < _BAR_LIMIT:
        return image.crop((0, bar, width, height - bar)), True
    return image, False


async def _fetch(session: aiohttp.ClientSession, videoid: str, name: str):
    url = f"https://i.ytimg.com/vi/{videoid}/{name}.jpg"
    try:
        async with session.get(url) as resp:
            if resp.status != 200:
                return None
            raw = await resp.read()
    except Exception:
        return None
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except Exception:
        return None
    if image.width < _MIN_WIDTH:
        return None
    return raw, image


async def get_thumb(videoid: str):
    if not videoid or str(videoid) in ("telegram", "soundcloud"):
        return FALLBACK_THUMB

    path = f"cache/{videoid}.jpg"
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path

    try:
        os.makedirs("cache", exist_ok=True)
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for name in _SOURCES:
                got = await _fetch(session, videoid, name)
                if not got:
                    continue
                raw, image = got
                image, trimmed = _trim_bars(image)
                if trimmed:
                    image.convert("RGB").save(path, "JPEG", quality=95)
                else:
                    with open(path, "wb") as f:
                        f.write(raw)
                return path
    except Exception:
        pass
    return FALLBACK_THUMB


async def gen_thumb(videoid: str):
    return await get_thumb(videoid)
