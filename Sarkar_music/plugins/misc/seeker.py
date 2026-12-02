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

import asyncio

from Sarkar_music.misc import db
from Sarkar_music.utils.database import get_active_chats, is_music_playing


async def timer():
    while not await asyncio.sleep(1):
        active_chats = await get_active_chats()
        for chat_id in active_chats:
            if not await is_music_playing(chat_id):
                continue
            playing = db.get(chat_id)
            if not playing:
                continue
            duration = int(playing[0]["seconds"])
            if duration == 0:
                continue
            if db[chat_id][0]["played"] >= duration:
                continue
            db[chat_id][0]["played"] += 1


asyncio.create_task(timer())
