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

from pyrogram import filters
from pyrogram.types import CallbackQuery, Message

from Sarkar_music import YouTube, app
from Sarkar_music.core.call import Sarkar
from Sarkar_music.misc import db
from Sarkar_music.utils import AdminRightsCheck, seconds_to_min
from Sarkar_music.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(
    filters.command(["seek", "cseek", "seekback", "cseekback"])
    & filters.group
    & ~BANNED_USERS
)
@AdminRightsCheck
async def seek_comm(cli, message: Message, _, chat_id):
    if len(message.command) == 1:
        return await message.reply_text(_["admin_20"])
    query = message.text.split(None, 1)[1].strip()
    if not query.isnumeric():
        return await message.reply_text(_["admin_21"])
    playing = db.get(chat_id)
    if not playing:
        return await message.reply_text(_["queue_2"])
    duration_seconds = int(playing[0]["seconds"])
    if duration_seconds == 0:
        return await message.reply_text(_["admin_22"])
    file_path = playing[0]["file"]
    duration_played = int(playing[0]["played"])
    duration_to_skip = int(query)
    duration = playing[0]["dur"]
    if message.command[0][-2] == "c":
        if (duration_played - duration_to_skip) <= 10:
            return await message.reply_text(
                text=_["admin_23"].format(seconds_to_min(duration_played), duration),
                reply_markup=close_markup(_),
            )
        to_seek = duration_played - duration_to_skip + 1
    else:
        if (duration_seconds - (duration_played + duration_to_skip)) <= 10:
            return await message.reply_text(
                text=_["admin_23"].format(seconds_to_min(duration_played), duration),
                reply_markup=close_markup(_),
            )
        to_seek = duration_played + duration_to_skip + 1
    mystic = await message.reply_text(_["admin_24"])
    if "vid_" in file_path:
        n, file_path = await YouTube.video(playing[0]["vidid"], True)
        if n == 0:
            return await message.reply_text(_["admin_22"])
    check = (playing[0]).get("speed_path")
    if check:
        file_path = check
    if "index_" in file_path:
        file_path = playing[0]["vidid"]
    try:
        await Sarkar.seek_stream(
            chat_id,
            file_path,
            seconds_to_min(to_seek),
            duration,
            playing[0]["streamtype"],
        )
    except:
        return await mystic.edit_text(_["admin_26"], reply_markup=close_markup(_))
    if message.command[0][-2] == "c":
        db[chat_id][0]["played"] -= duration_to_skip
    else:
        db[chat_id][0]["played"] += duration_to_skip
    await mystic.edit_text(
        text=_["admin_25"].format(seconds_to_min(to_seek), message.from_user.mention),
        reply_markup=close_markup(_),
    )


@app.on_callback_query(filters.regex(r"^seek_(forward|backward)_20") & ~BANNED_USERS)
async def seek_20_callback(_, CallbackQuery: CallbackQuery):
    data = CallbackQuery.data.split("|")
    action = data[0]
    chat_id = int(data[1]) if len(data) > 1 else CallbackQuery.message.chat.id

    playing = db.get(chat_id)
    if not playing:
        return await CallbackQuery.answer("Koi song play nahi ho raha!", show_alert=True)

    duration_seconds = int(playing[0]["seconds"])
    if duration_seconds == 0:
        return await CallbackQuery.answer("Live stream seek nahi kar sakte!", show_alert=True)

    file_path = playing[0]["file"]
    duration_played = int(playing[0]["played"])
    duration = playing[0]["dur"]

    if action == "seek_backward_20":
        to_seek = max(1, duration_played - 20)
    else:
        if (duration_seconds - (duration_played + 20)) <= 10:
            return await CallbackQuery.answer("Song khatam hone wala hai!", show_alert=True)
        to_seek = duration_played + 20 + 1

    if "vid_" in file_path:
        n, file_path = await YouTube.video(playing[0]["vidid"], True)
        if n == 0:
            return await CallbackQuery.answer("Video seek nahi ho paya!", show_alert=True)

    check = (playing[0]).get("speed_path")
    if check:
        file_path = check
    if "index_" in file_path:
        file_path = playing[0]["vidid"]

    await CallbackQuery.answer(
        "⏩ +20s seeking..." if action == "seek_forward_20" else "⏪ -20s seeking..."
    )

    try:
        await Sarkar.seek_stream(
            chat_id,
            file_path,
            seconds_to_min(to_seek),
            duration,
            playing[0]["streamtype"],
        )
    except Exception:
        return await CallbackQuery.answer("Seek failed!", show_alert=True)

    if action == "seek_backward_20":
        db[chat_id][0]["played"] = max(0, duration_played - 20)
    else:
        db[chat_id][0]["played"] += 20
