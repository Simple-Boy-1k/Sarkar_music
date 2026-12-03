# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

from pyrogram import filters
from pyrogram.enums import ButtonStyle, ChatMemberStatus
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from Sarkar_music import app
from Sarkar_music.core.call import (
    get_cache_channel,
    get_cached_count,
    set_cache_channel,
)
from Sarkar_music.core.mongo import mongodb
from Sarkar_music.misc import SUDOERS
from Sarkar_music.utils.inline.play import autoplay_inline_button, set_autoplay_cache
from config import BANNED_USERS

autoplay_db = mongodb.autoplay


async def is_autoplay(chat_id: int) -> bool:
    data = await autoplay_db.find_one({"chat_id": chat_id})
    enabled = bool(data and data.get("enabled", False))
    set_autoplay_cache(chat_id, enabled)
    return enabled


async def autoplay_on(chat_id: int):
    await autoplay_db.update_one(
        {"chat_id": chat_id},
        {"$set": {"enabled": True}},
        upsert=True,
    )
    set_autoplay_cache(chat_id, True)


async def autoplay_off(chat_id: int):
    await autoplay_db.update_one(
        {"chat_id": chat_id},
        {"$set": {"enabled": False}},
        upsert=True,
    )
    set_autoplay_cache(chat_id, False)


def _autoplay_text(mode: bool) -> str:
    status = "ᴇɴᴀʙʟᴇᴅ" if mode else "ᴅɪsᴀʙʟᴇᴅ"
    return (
        "🔄 <b>ᴀᴜᴛᴏᴘʟᴀʏ ᴍᴏᴅᴇ</b>\n\n"
        "ᴛᴜʀɴ ᴛʜɪs ᴏɴ ᴛᴏ ᴋᴇᴇᴘ ᴛʜᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴠɪʙɪɴɢ. "
        "ᴀꜰᴛᴇʀ ᴛʜᴇ ǫᴜᴇᴜᴇ ꜰɪɴɪsʜᴇs ᴏʀ ʏᴏᴜ sᴋɪᴘ, "
        "ᴍᴏᴏᴅ-ᴍᴀᴛᴄʜᴇᴅ sᴜᴘᴇʀʜɪᴛ ᴛʀᴀᴄᴋs ᴡɪʟʟ ᴘʟᴀʏ ɴᴏɴ-sᴛᴏᴘ ᴡɪᴛʜᴏᴜᴛ ʀᴇᴘᴇᴀᴛs.\n\n"
        f"<b>sᴛᴀᴛᴜs:</b> <code>{status}</code>"
    )


def _autoplay_markup(chat_id: int, mode: bool) -> InlineKeyboardMarkup:
    btn_text = "🎶 ᴀᴜᴛᴏᴘʟᴀʏ: ᴇɴᴀʙʟᴇᴅ" if mode else "🎶 ᴀᴜᴛᴏᴘʟᴀʏ: ᴅɪsᴀʙʟᴇᴅ"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=btn_text,
                    callback_data=f"autoplay_toggle|{chat_id}",
                    style=ButtonStyle.DEFAULT,
                )
            ],
            [
                InlineKeyboardButton(
                    text="🗑",
                    callback_data="close",
                    style=ButtonStyle.DEFAULT,
                )
            ],
        ]
    )


async def _is_admin(chat_id: int, user_id: int) -> bool:
    if user_id in SUDOERS:
        return True
    try:
        member = await app.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


@app.on_message(filters.command(["autoplay"]) & filters.group & ~BANNED_USERS)
async def autoplay_command(client, message: Message):
    if not message.from_user or not await _is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("<b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴀᴜᴛᴏᴘʟᴀʏ.</b>")

    chat_id = message.chat.id
    mode = await is_autoplay(chat_id)
    await message.reply_text(
        _autoplay_text(mode),
        reply_markup=_autoplay_markup(chat_id, mode),
    )


@app.on_message(filters.command(["setcache"]) & SUDOERS)
async def set_cache_cmd(client, message: Message):
    if len(message.command) < 2:
        cid = await get_cache_channel()
        total = await get_cached_count()
        return await message.reply_text(
            '<blockquote><emoji id="5258332798409783582">🚀</emoji> '
            "<b>ᴛᴇʟᴇɢʀᴀᴍ ᴀᴜᴅɪᴏ ᴄᴀᴄʜᴇ</b>\n\n"
            f"<b>• ᴄʜᴀɴɴᴇʟ :</b> <code>{cid or 'ɴᴏᴛ sᴇᴛ'}</code>\n"
            f"<b>• ᴄᴀᴄʜᴇᴅ sᴏɴɢs :</b> <code>{total}</code>\n\n"
            "• sᴇᴛ : <code>/setcache -100xxxxxxxxxx</code>\n"
            "• ᴏꜰꜰ : <code>/setcache off</code></blockquote>"
        )
    arg = message.command[1].strip().lower()
    if arg in ("off", "disable", "none", "0"):
        await set_cache_channel(None)
        return await message.reply_text(
            '<blockquote><emoji id="5377377257356537351">🌙</emoji> '
            "<b>ᴄᴀᴄʜᴇ ᴄʜᴀɴɴᴇʟ ᴅɪsᴀʙʟᴇᴅ.</b></blockquote>"
        )
    try:
        cid = int(arg)
    except ValueError:
        return await message.reply_text(
            '<blockquote><emoji id="5397982951369622729">🏴‍☠️</emoji> '
            "<b>ɪɴᴠᴀʟɪᴅ ᴄʜᴀɴɴᴇʟ ɪᴅ. ᴜsᴇ :</b> <code>/setcache -100xxxxxxxxxx</code></blockquote>"
        )
    await set_cache_channel(cid)
    await message.reply_text(
        '<blockquote><emoji id="5222108309795908493">✨</emoji> '
        f"<b>ᴄᴀᴄʜᴇ ᴄʜᴀɴɴᴇʟ sᴇᴛ :</b> <code>{cid}</code>\n\n"
        "ᴍᴀᴋᴇ sᴜʀᴇ ᴛʜᴇ ʙᴏᴛ ɪs ᴀɴ ᴀᴅᴍɪɴ ɪɴ ᴛʜɪs ᴄʜᴀɴɴᴇʟ.</blockquote>"
    )


@app.on_callback_query(filters.regex(r"^autoplay_toggle\|") & ~BANNED_USERS)
async def autoplay_toggle_cb(client, CallbackQuery: CallbackQuery):
    chat_id = int(CallbackQuery.data.split("|")[1])
    check_chat = CallbackQuery.message.chat.id if CallbackQuery.message else chat_id

    if not CallbackQuery.from_user or not await _is_admin(
        check_chat, CallbackQuery.from_user.id
    ):
        return await CallbackQuery.answer(
            "ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴛᴏɢɢʟᴇ ᴀᴜᴛᴏᴘʟᴀʏ!",
            show_alert=True,
        )

    mode = await is_autoplay(chat_id)
    if mode:
        await autoplay_off(chat_id)
        new_mode = False
        toast = "ᴀᴜᴛᴏᴘʟᴀʏ : ᴏꜰꜰ"
    else:
        await autoplay_on(chat_id)
        new_mode = True
        toast = "ᴀᴜᴛᴏᴘʟᴀʏ : ᴏɴ"

    await CallbackQuery.answer(toast, show_alert=False)

    if CallbackQuery.message and CallbackQuery.message.photo:
        markup = CallbackQuery.message.reply_markup
        if markup and markup.inline_keyboard:
            rows = []
            for row in markup.inline_keyboard:
                new_row = []
                for btn in row:
                    if btn.callback_data and btn.callback_data.startswith("autoplay_toggle|"):
                        new_row.append(autoplay_inline_button(chat_id))
                    else:
                        new_row.append(btn)
                rows.append(new_row)
            try:
                await CallbackQuery.message.edit_reply_markup(
                    reply_markup=InlineKeyboardMarkup(rows)
                )
            except Exception:
                pass
    else:
        try:
            await CallbackQuery.message.edit_text(
                _autoplay_text(new_mode),
                reply_markup=_autoplay_markup(chat_id, new_mode),
            )
        except Exception:
            pass
