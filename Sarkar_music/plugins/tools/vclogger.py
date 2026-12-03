# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import asyncio
import inspect

from pyrogram import filters
from pyrogram.enums import ButtonStyle, ChatMemberStatus
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from Sarkar_music import LOGGER, app
from Sarkar_music.core.call import Sarkar
from Sarkar_music.core.mongo import mongodb
from Sarkar_music.misc import SUDOERS, db
from Sarkar_music.utils.database import get_active_chats, group_assistant
from config import BANNED_USERS

vclog_db = mongodb.vclogger

_VC_MEMBERS = {}
_USER_INFO_CACHE = {}
_CHAT_LINK_CACHE = {}

_HAS_ICON = (
    "icon_custom_emoji_id"
    in inspect.signature(InlineKeyboardButton.__init__).parameters
)

_VC_EMOJI_ID = "5933749305155260825"
_LEAVE_EMOJI_ID = "5407085262675138025"


def _btn(text, eid=None, **kw):
    if _HAS_ICON and eid:
        kw["icon_custom_emoji_id"] = str(eid)
    return InlineKeyboardButton(text=text, **kw)


async def is_vclog_enabled(chat_id: int) -> bool:
    try:
        doc = await vclog_db.find_one({"chat_id": int(chat_id)})
        if doc is None:
            return True
        return bool(doc.get("enabled", True))
    except Exception:
        return True


async def set_vclog_enabled(chat_id: int, enabled: bool):
    await vclog_db.update_one(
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


def _vclog_text(mode: bool) -> str:
    status = "ᴇɴᴀʙʟᴇᴅ" if mode else "ᴅɪsᴀʙʟᴇᴅ"
    return (
        f'<blockquote><emoji id="{_VC_EMOJI_ID}">🎧</emoji> '
        "<b>ᴠᴄ ʟᴏɢɢᴇʀ</b>\n\n"
        "sᴇɴᴅs ᴀʟᴇʀᴛs ᴡʜᴇɴ ᴍᴇᴍʙᴇʀs ᴊᴏɪɴ ᴏʀ ʟᴇᴀᴠᴇ ᴛʜᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ.\n\n"
        f"<b>• sᴛᴀᴛᴜs :</b> <code>{status}</code></blockquote>"
    )


def _vclog_markup(chat_id: int, mode: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                _btn(
                    text="ᴠᴄ ʟᴏɢɢᴇʀ : ᴏɴ" if mode else "ᴠᴄ ʟᴏɢɢᴇʀ : ᴏꜰꜰ",
                    eid="5084979757905347540" if mode else "5927022501606460935",
                    callback_data=f"vclog_toggle|{chat_id}",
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


async def _auto_delete(msg: Message, delay: int = 8):
    await asyncio.sleep(delay)
    try:
        await msg.delete()
    except Exception:
        pass


async def _get_user_meta(chat_id: int, user_id: int):
    uid = int(user_id)
    mention = _USER_INFO_CACHE.get(uid)
    if not mention:
        try:
            user = await app.get_users(uid)
            mention = user.mention
        except Exception:
            mention = f'<a href="tg://user?id={uid}">ᴜsᴇʀ</a>'
        if len(_USER_INFO_CACHE) > 500:
            _USER_INFO_CACHE.clear()
        _USER_INFO_CACHE[uid] = mention

    role = "ᴍᴇᴍʙᴇʀ"
    try:
        member = await app.get_chat_member(chat_id, uid)
        if member.status == ChatMemberStatus.OWNER:
            role = "ᴏᴡɴᴇʀ"
        elif member.status == ChatMemberStatus.ADMINISTRATOR:
            role = "ᴀᴅᴍɪɴ"
    except Exception:
        pass
    return mention, role


async def _get_vc_url(chat_id: int) -> str:
    cached = _CHAT_LINK_CACHE.get(chat_id)
    if cached:
        return cached

    vc_url = ""
    try:
        chat = await app.get_chat(chat_id)
        if getattr(chat, "username", None):
            vc_url = f"https://t.me/{chat.username}?videochat"
    except Exception:
        pass

    if not vc_url:
        cid_str = str(chat_id)
        if cid_str.startswith("-100"):
            clean_id = cid_str[4:]
        elif cid_str.startswith("-"):
            clean_id = cid_str[1:]
        else:
            clean_id = cid_str
        vc_url = f"https://t.me/c/{clean_id}?videochat"

    if len(_CHAT_LINK_CACHE) > 300:
        _CHAT_LINK_CACHE.clear()
    _CHAT_LINK_CACHE[chat_id] = vc_url
    return vc_url


async def _join_vc_markup(
    chat_id: int, style: ButtonStyle = ButtonStyle.SUCCESS
) -> InlineKeyboardMarkup:
    vc_url = await _get_vc_url(chat_id)
    return InlineKeyboardMarkup(
        [
            [
                _btn(
                    text="ᴊᴏɪɴ ᴠᴄ",
                    eid=_VC_EMOJI_ID,
                    url=vc_url,
                    style=style,
                )
            ]
        ]
    )


def _get_skip_ids() -> set:
    skip = set()
    if getattr(app, "id", None):
        skip.add(int(app.id))
    for attr in ("userbot1", "userbot2", "userbot3", "userbot4", "userbot5"):
        ub = getattr(Sarkar, attr, None)
        me = getattr(ub, "me", None)
        if me and getattr(me, "id", None):
            skip.add(int(me.id))
    return skip


@app.on_message(filters.command(["vclogger", "vclog"]) & filters.group & ~BANNED_USERS)
async def vclogger_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text(
            '<blockquote><emoji id="5116116063188157350">🥷</emoji> '
            "<b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴠᴄ ʟᴏɢɢᴇʀ.</b></blockquote>"
        )

    chat_id = message.chat.id
    if len(message.command) >= 2:
        arg = message.command[1].strip().lower()
        if arg in ("on", "enable"):
            await set_vclog_enabled(chat_id, True)
            return await message.reply_text(
                _vclog_text(True), reply_markup=_vclog_markup(chat_id, True)
            )
        if arg in ("off", "disable"):
            await set_vclog_enabled(chat_id, False)
            return await message.reply_text(
                _vclog_text(False), reply_markup=_vclog_markup(chat_id, False)
            )

    mode = await is_vclog_enabled(chat_id)
    await message.reply_text(
        _vclog_text(mode), reply_markup=_vclog_markup(chat_id, mode)
    )


@app.on_callback_query(filters.regex(r"^vclog_toggle\|") & ~BANNED_USERS)
async def vclog_toggle_cb(client, CallbackQuery: CallbackQuery):
    chat_id = int(CallbackQuery.data.split("|")[1])
    if not CallbackQuery.from_user or not await _is_admin(
        chat_id, CallbackQuery.from_user.id
    ):
        return await CallbackQuery.answer(
            "ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴛᴏɢɢʟᴇ ᴠᴄ ʟᴏɢɢᴇʀ!", show_alert=True
        )

    mode = await is_vclog_enabled(chat_id)
    new_mode = not mode
    await set_vclog_enabled(chat_id, new_mode)
    await CallbackQuery.answer(
        "ᴠᴄ ʟᴏɢɢᴇʀ : ᴏɴ" if new_mode else "ᴠᴄ ʟᴏɢɢᴇʀ : ᴏꜰꜰ", show_alert=False
    )
    try:
        await CallbackQuery.message.edit_text(
            _vclog_text(new_mode), reply_markup=_vclog_markup(chat_id, new_mode)
        )
    except Exception:
        pass


def _make_add_btn():
    import inspect
    from pyrogram.types import InlineKeyboardButton
    url = f"https://t.me/{app.username}?startgroup=true&admin=change_info+delete_messages+restrict_members+invite_users+pin_messages+manage_video_chats+promote_members+manage_chat"
    kw = {"text": "ᴀᴅᴅ ᴍᴇ", "url": url, "style": ButtonStyle.PRIMARY}
    if "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton.__init__).parameters:
        kw["icon_custom_emoji_id"] = "5219834485389927168"
    return InlineKeyboardButton(**kw)


def _admin_add_markup():
    from pyrogram.types import InlineKeyboardMarkup
    return InlineKeyboardMarkup([[_make_add_btn()]])


@app.on_message(filters.video_chat_started & filters.group)
async def vc_started_handler(client, message: Message):
    if not await is_vclog_enabled(message.chat.id):
        return
    by = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    try:
        await message.reply_text(
            f"<blockquote><emoji id=\"{_VC_EMOJI_ID}\">🔥</emoji> <b>ᴠᴏɪᴄᴇ ᴄʜᴀᴛ sᴛᴀʀᴛᴇᴅ</b>\n\n<b>• ʙʏ :</b> {by}</blockquote>",
            reply_markup=_admin_add_markup(),
        )
    except Exception:
        pass


@app.on_message(filters.video_chat_ended & filters.group)
async def vc_ended_handler(client, message: Message):
    if not await is_vclog_enabled(message.chat.id):
        return
    by = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    dur = getattr(message.video_chat_ended, "duration", 0) or 0
    m, s = divmod(int(dur), 60)
    h, m = divmod(m, 60)
    dur_txt = f"{h}h {m}m {s}s" if h else (f"{m}m {s}s" if m else f"{s}s")
    try:
        await message.reply_text(
            f"<blockquote><emoji id=\"{_VC_EMOJI_ID}\">🎺</emoji> <b>ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴇɴᴅᴇᴅ</b>\n\n<b>• ʙʏ :</b> {by}\n<b>• ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{dur_txt}</code></blockquote>",
            reply_markup=_admin_add_markup(),
        )
    except Exception:
        pass


@app.on_message(filters.video_chat_members_invited & filters.group)
async def vc_invited_handler(client, message: Message):
    from pyrogram.types import InlineKeyboardMarkup
    if not await is_vclog_enabled(message.chat.id):
        return
    if not message.video_chat_members_invited:
        return
    users = message.video_chat_members_invited.users or []
    if not users:
        return
    inviter = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    invited = ", ".join(u.mention for u in users[:5])
    try:
        add_btn = _make_add_btn()
        vc_markup = await _join_vc_markup(message.chat.id, ButtonStyle.SUCCESS)
        if vc_markup and getattr(vc_markup, "inline_keyboard", None):
            markup = InlineKeyboardMarkup([vc_markup.inline_keyboard[0] + [add_btn]])
        else:
            markup = InlineKeyboardMarkup([[add_btn]])
        await message.reply_text(
            f"<blockquote><emoji id=\"{_VC_EMOJI_ID}\">🎧</emoji> <b>{inviter}</b> ɪɴᴠɪᴛᴇᴅ <b>{invited}</b> ᴛᴏ ᴠᴄ.</blockquote>",
            reply_markup=markup,
        )
    except Exception:
        pass


async def _vc_participant_watcher():
    while not await asyncio.sleep(4):
        try:
            active_chats = set(await get_active_chats())
            for stale in list(_VC_MEMBERS.keys()):
                if stale not in active_chats:
                    _VC_MEMBERS.pop(stale, None)

            if not active_chats:
                continue

            skip_ids = _get_skip_ids()

            for chat_id in list(active_chats):
                try:
                    playing = db.get(chat_id)
                    target_chat = (
                        playing[0].get("chat_id", chat_id)
                        if playing and isinstance(playing[0], dict)
                        else chat_id
                    )
                    if not await is_vclog_enabled(target_chat):
                        continue

                    assistant = await group_assistant(Sarkar, chat_id)
                    participants = await assistant.get_participants(chat_id)
                    current_ids = {
                        int(p.user_id)
                        for p in (participants or [])
                        if getattr(p, "user_id", None)
                        and int(p.user_id) not in skip_ids
                    }

                    if chat_id not in _VC_MEMBERS:
                        _VC_MEMBERS[chat_id] = current_ids
                        continue

                    prev_ids = _VC_MEMBERS[chat_id]
                    joined = current_ids - prev_ids
                    left = prev_ids - current_ids
                    _VC_MEMBERS[chat_id] = current_ids

                    if joined:
                        join_btn = await _join_vc_markup(
                            target_chat, ButtonStyle.SUCCESS
                        )
                        for uid in list(joined)[:3]:
                            mention, role = await _get_user_meta(target_chat, uid)
                            text = (
                                f'<blockquote><emoji id="{_VC_EMOJI_ID}">🎧</emoji> '
                                "<b>ᴊᴏɪɴᴇᴅ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
                                f"<b>• ᴜsᴇʀ :</b> {mention}\n"
                                f"<b>• ɪᴅ :</b> <code>{uid}</code>\n"
                                f"<b>• ᴀᴜᴛʜ :</b> {role}</blockquote>"
                            )
                            try:
                                sent = await app.send_message(
                                    target_chat,
                                    text,
                                    reply_markup=join_btn,
                                )
                                asyncio.create_task(_auto_delete(sent, 20))
                            except Exception:
                                pass

                    if left:
                        leave_btn = await _join_vc_markup(
                            target_chat, ButtonStyle.PRIMARY
                        )
                        for uid in list(left)[:3]:
                            mention, _role = await _get_user_meta(target_chat, uid)
                            text = (
                                f'<blockquote><emoji id="{_LEAVE_EMOJI_ID}">🌙</emoji> '
                                "<b>ʟᴇꜰᴛ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
                                f"<b>• ᴜsᴇʀ :</b> {mention}\n"
                                f"<b>• ɪᴅ :</b> <code>{uid}</code></blockquote>"
                            )
                            try:
                                sent = await app.send_message(
                                    target_chat,
                                    text,
                                    reply_markup=leave_btn,
                                )
                                asyncio.create_task(_auto_delete(sent, 20))
                            except Exception:
                                pass
                except Exception:
                    continue
        except Exception as e:
            LOGGER(__name__).warning(f"VC logger watcher error: {e}")


asyncio.create_task(_vc_participant_watcher())
