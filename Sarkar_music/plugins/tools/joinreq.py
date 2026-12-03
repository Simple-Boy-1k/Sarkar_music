# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import html
import inspect
import random

from pyrogram import filters
from pyrogram.enums import ButtonStyle, ChatMemberStatus
from pyrogram.types import (
    CallbackQuery,
    ChatJoinRequest,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import config
from Sarkar_music import LOGGER, app
from Sarkar_music.core.mongo import mongodb
from Sarkar_music.misc import SUDOERS
from Sarkar_music.utils.database import add_served_user
from config import BANNED_USERS

joinreq_db = mongodb.joinreq_dm

_COLORS = [
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
    ButtonStyle.DEFAULT,
]
_HAS_ICON = (
    "icon_custom_emoji_id"
    in inspect.signature(InlineKeyboardButton.__init__).parameters
)


def _btn(text, eid=None, **kw):
    if _HAS_ICON and eid:
        kw["icon_custom_emoji_id"] = str(eid)
    return InlineKeyboardButton(text=text, **kw)


def _auto_color():
    return random.choice(_COLORS)


async def is_joinreq_dm_enabled(chat_id: int) -> bool:
    try:
        doc = await joinreq_db.find_one({"chat_id": int(chat_id)})
        if doc is None:
            return True
        return bool(doc.get("enabled", True))
    except Exception:
        return True


async def set_joinreq_dm_enabled(chat_id: int, enabled: bool):
    await joinreq_db.update_one(
        {"chat_id": int(chat_id)},
        {"$set": {"enabled": bool(enabled)}},
        upsert=True,
    )


async def _is_admin(chat_id: int, user_id: int) -> bool:
    if user_id in SUDOERS:
        return True
    try:
        member = await app.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def _joinreq_panel_text(mode: bool) -> str:
    status = "ᴇɴᴀʙʟᴇᴅ" if mode else "ᴅɪsᴀʙʟᴇᴅ"
    icon = (
        '<emoji id="5084979757905347540">✅</emoji>'
        if mode
        else '<emoji id="5116151848855667552">🚫</emoji>'
    )
    return (
        '<blockquote><emoji id="5116380246626534280">🛸</emoji> '
        "<b>ᴊᴏɪɴ ʀᴇǫᴜᴇsᴛ ᴀᴜᴛᴏ-ᴅᴍ</b>\n\n"
        "ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ᴅᴍs ᴀɴᴅ ᴀᴄᴛɪᴠᴀᴛᴇs ᴛʜᴇ ʙᴏᴛ ꜰᴏʀ ᴜsᴇʀs ᴡʜᴏ sᴇɴᴅ ᴀ ᴊᴏɪɴ ʀᴇǫᴜᴇsᴛ ᴛᴏ ᴛʜɪs ᴄʜᴀᴛ.\n\n"
        f"{icon} <b>sᴛᴀᴛᴜs :</b> <code>{status}</code></blockquote>"
    )


def _joinreq_panel_markup(chat_id: int, mode: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                _btn(
                    text="ᴀᴜᴛᴏ-ᴅᴍ : ᴏɴ" if mode else "ᴀᴜᴛᴏ-ᴅᴍ : ᴏꜰꜰ",
                    eid="5084979757905347540" if mode else "5116151848855667552",
                    callback_data=f"joinreq_toggle|{chat_id}",
                    style=ButtonStyle.SUCCESS if mode else ButtonStyle.DANGER,
                )
            ],
            [
                _btn(
                    text="ᴄʟᴏsᴇ",
                    eid="5122933683820430249",
                    callback_data="close",
                    style=ButtonStyle.DEFAULT,
                )
            ],
        ]
    )


@app.on_message(filters.command(["joinreq", "reqdm"]) & filters.group & ~BANNED_USERS)
async def joinreq_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text(
            '<emoji id="5116116063188157350">🥷</emoji> '
            "<b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴊᴏɪɴ ʀᴇǫᴜᴇsᴛ ᴅᴍ.</b>"
        )

    chat_id = message.chat.id
    if len(message.command) >= 2:
        arg = message.command[1].strip().lower()
        if arg in ("on", "enable"):
            await set_joinreq_dm_enabled(chat_id, True)
            return await message.reply_text(
                _joinreq_panel_text(True),
                reply_markup=_joinreq_panel_markup(chat_id, True),
            )
        if arg in ("off", "disable"):
            await set_joinreq_dm_enabled(chat_id, False)
            return await message.reply_text(
                _joinreq_panel_text(False),
                reply_markup=_joinreq_panel_markup(chat_id, False),
            )

    mode = await is_joinreq_dm_enabled(chat_id)
    await message.reply_text(
        _joinreq_panel_text(mode),
        reply_markup=_joinreq_panel_markup(chat_id, mode),
    )


@app.on_callback_query(filters.regex(r"^joinreq_toggle\|") & ~BANNED_USERS)
async def joinreq_toggle_cb(client, CallbackQuery: CallbackQuery):
    chat_id = int(CallbackQuery.data.split("|")[1])
    if not CallbackQuery.from_user or not await _is_admin(
        chat_id, CallbackQuery.from_user.id
    ):
        return await CallbackQuery.answer(
            "ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴛᴏɢɢʟᴇ ᴛʜɪs!", show_alert=True
        )

    mode = await is_joinreq_dm_enabled(chat_id)
    new_mode = not mode
    await set_joinreq_dm_enabled(chat_id, new_mode)
    await CallbackQuery.answer(
        "ᴀᴜᴛᴏ-ᴅᴍ : ᴏɴ" if new_mode else "ᴀᴜᴛᴏ-ᴅᴍ : ᴏꜰꜰ", show_alert=False
    )
    try:
        await CallbackQuery.message.edit_text(
            _joinreq_panel_text(new_mode),
            reply_markup=_joinreq_panel_markup(chat_id, new_mode),
        )
    except Exception:
        pass


@app.on_chat_join_request()
async def auto_join_request_dm(client, request: ChatJoinRequest):
    user = request.from_user
    chat = request.chat
    if not user or user.is_bot or not chat:
        return

    if not await is_joinreq_dm_enabled(chat.id):
        return

    try:
        await add_served_user(user.id)
    except Exception as e:
        LOGGER(__name__).warning(f"JoinReq add_served_user error: {e}")

    chat_title = html.escape(chat.title or "ᴛʜᴇ ɢʀᴏᴜᴘ")
    bot_name = html.escape(getattr(app, "name", "ᴠᴀɴsʜɪᴋᴀ ᴍᴜsɪᴄ") or "ᴠᴀɴsʜɪᴋᴀ ᴍᴜsɪᴄ")

    caption = (
        '<blockquote><emoji id="5084613633418199991">🦋</emoji> '
        f"<b>ʜᴇʟʟᴏ {user.mention}</b>\n"
        f"<b>ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ {bot_name}</b></blockquote>\n"
        '<blockquote><emoji id="5084979757905347540">✅</emoji> '
        f"<b>ʏᴏᴜʀ ᴊᴏɪɴ ʀᴇǫᴜᴇsᴛ ꜰᴏʀ {chat_title} ʜᴀs ʙᴇᴇɴ ʀᴇᴄᴇɪᴠᴇᴅ.</b>\n\n"
        '<emoji id="6152351737383493164">🎧</emoji> '
        "<b>ᴀ ᴘʀᴇᴍɪᴜᴍ ᴀᴜᴅɪᴏ sᴛʀᴇᴀᴍɪɴɢ ᴇɴɢɪɴᴇ ᴄʀᴀꜰᴛᴇᴅ ꜰᴏʀ ᴠᴏɪᴄᴇ ᴄʜᴀᴛs.</b>\n"
        '<emoji id="5172632227871196306">🌟</emoji> '
        "<b>ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴀᴅᴅ ᴍᴇ ᴛᴏ ʏᴏᴜʀ ɢʀᴏᴜᴘ ᴏʀ ᴇxᴘʟᴏʀᴇ ᴄᴏᴍᴍᴀɴᴅs.</b></blockquote>"
    )

    buttons = InlineKeyboardMarkup(
        [
            [
                _btn(
                    text="ᴀᴅᴅ ᴍᴇ ɪɴ ʏᴏᴜʀ ɢʀᴏᴜᴘ",
                    eid="5118454879039259395",
                    url=f"https://t.me/{app.username}?startgroup=true",
                    style=_auto_color(),
                )
            ],
            [
                _btn(
                    text="sᴜᴘᴘᴏʀᴛ",
                    eid="5463298868387012237",
                    url=config.SUPPORT_GROUP,
                    style=_auto_color(),
                ),
                _btn(
                    text="ᴜᴘᴅᴀᴛᴇs",
                    eid="5116380246626534280",
                    url=config.SUPPORT_CHANNEL,
                    style=_auto_color(),
                ),
            ],
            [
                _btn(
                    text="ʜᴇʟᴘ & ᴄᴏᴍᴍᴀɴᴅs",
                    eid="5172834782823842584",
                    callback_data="settings_back_helper",
                    style=_auto_color(),
                )
            ],
        ]
    )

    start_img = getattr(config, "START_IMG_URL", None)
    try:
        if start_img:
            await app.send_photo(
                chat_id=user.id,
                photo=start_img,
                caption=caption,
                reply_markup=buttons,
            )
        else:
            await app.send_message(
                chat_id=user.id,
                text=caption,
                reply_markup=buttons,
            )
    except Exception as e:
        LOGGER(__name__).warning(f"JoinReq DM send error for {user.id}: {e}")
