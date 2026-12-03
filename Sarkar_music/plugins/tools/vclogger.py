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


_ACTIVE_VC_CHATS = set()
_CALL_TO_CHAT = {}
_VC_SEEN_USERS = {}
_RECENT_VC_EVENTS = {}


def _make_add_btn():
    import inspect
    from pyrogram.types import InlineKeyboardButton
    url = f"https://t.me/{app.username}?startgroup=true&admin=change_info+delete_messages+restrict_members+invite_users+pin_messages+manage_video_chats+promote_members+manage_chat"
    kw = {"text": "ᴀᴅᴅ ᴍᴇ", "url": url, "style": ButtonStyle.PRIMARY}
    if "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton.__init__).parameters:
        kw["icon_custom_emoji_id"] = "5116296632203216188"
    return InlineKeyboardButton(**kw)


def _admin_add_markup():
    from pyrogram.types import InlineKeyboardMarkup
    return InlineKeyboardMarkup([[_make_add_btn()]])


@app.on_message(filters.video_chat_started & filters.group)
async def vc_started_handler(client, message: Message):
    _ACTIVE_VC_CHATS.add(message.chat.id)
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
    _ACTIVE_VC_CHATS.discard(message.chat.id)
    _VC_SEEN_USERS.pop(message.chat.id, None)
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
    _ACTIVE_VC_CHATS.add(message.chat.id)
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


async def _send_vc_member_alert(chat_id, uid, action, user_obj=None):
    import html
    import time
    if not await is_vclog_enabled(chat_id):
        return
    bot_id = getattr(app, "id", None)
    if bot_id and uid == bot_id:
        return
    now = time.time()
    ev_key = (chat_id, uid, action)
    if now - _RECENT_VC_EVENTS.get(ev_key, 0) < 5:
        return
    _RECENT_VC_EVENTS[ev_key] = now

    first = getattr(user_obj, "first_name", "") or ""
    last = getattr(user_obj, "last_name", "") or ""
    uname = getattr(user_obj, "username", None)
    if not first:
        try:
            usr = await app.get_users(uid)
            first = getattr(usr, "first_name", "") or ""
            last = getattr(usr, "last_name", "") or ""
            uname = getattr(usr, "username", None)
        except Exception:
            pass

    full_name = f"{first} {last}".strip() or "User"
    uname_txt = f"@{uname}" if uname else "None"
    mention = f"<a href=\"tg://user?id={uid}\">{html.escape(full_name)}</a>"

    if action == "join":
        btn = await _join_vc_markup(chat_id, ButtonStyle.SUCCESS)
        txt = (
            f"<blockquote><emoji id=\"{_VC_EMOJI_ID}\">🎧</emoji> <b>ᴊᴏɪɴᴇᴅ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
            f"<b>• ɴᴀᴍᴇ :</b> {mention}\n"
            f"<b>• ɪᴅ :</b> <code>{uid}</code>\n"
            f"<b>• ᴜsᴇʀɴᴀᴍᴇ :</b> {uname_txt}</blockquote>"
        )
    else:
        btn = await _join_vc_markup(chat_id, ButtonStyle.PRIMARY)
        txt = (
            f"<blockquote><emoji id=\"{_LEAVE_EMOJI_ID}\">🌙</emoji> <b>ʟᴇꜰᴛ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
            f"<b>• ɴᴀᴍᴇ :</b> {mention}\n"
            f"<b>• ɪᴅ :</b> <code>{uid}</code>\n"
            f"<b>• ᴜsᴇʀɴᴀᴍᴇ :</b> {uname_txt}</blockquote>"
        )

    try:
        sent = await app.send_message(chat_id, txt, reply_markup=btn)
        asyncio.create_task(_auto_delete(sent, 20))
    except Exception:
        pass


async def _ub_vc_raw_handler(client, update, users, chats):
    from pyrogram import raw
    if isinstance(update, raw.types.UpdateGroupCall):
        cid = getattr(update, "chat_id", None)
        call_id = getattr(getattr(update, "call", None), "id", None)
        if cid and call_id:
            if cid in (chats or {}) and isinstance(chats[cid], raw.types.Chat):
                _CALL_TO_CHAT[call_id] = -int(cid)
            else:
                _CALL_TO_CHAT[call_id] = int(f"-100{cid}")
            _ACTIVE_VC_CHATS.add(_CALL_TO_CHAT[call_id])
        return

    if not isinstance(update, raw.types.UpdateGroupCallParticipants):
        return

    call_id = getattr(getattr(update, "call", None), "id", None)
    chat_id = None
    for cid, chat_obj in (chats or {}).items():
        if isinstance(chat_obj, raw.types.Channel):
            chat_id = int(f"-100{cid}")
            break
        if isinstance(chat_obj, raw.types.Chat):
            chat_id = -int(cid)
            break

    if chat_id and call_id:
        _CALL_TO_CHAT[call_id] = chat_id
    elif call_id:
        chat_id = _CALL_TO_CHAT.get(call_id)

    if not chat_id:
        return

    _ACTIVE_VC_CHATS.add(chat_id)
    ub_id = getattr(getattr(client, "me", None), "id", None)
    seen = _VC_SEEN_USERS.setdefault(chat_id, set())
    for p in getattr(update, "participants", []) or []:
        peer = getattr(p, "peer", None)
        if not isinstance(peer, raw.types.PeerUser):
            continue
        uid = peer.user_id
        if ub_id and uid == ub_id:
            continue
        u_obj = (users or {}).get(uid)
        if getattr(p, "just_joined", False):
            seen.add(uid)
            asyncio.create_task(_send_vc_member_alert(chat_id, uid, "join", u_obj))
        elif getattr(p, "left", False):
            seen.discard(uid)
            asyncio.create_task(_send_vc_member_alert(chat_id, uid, "left", u_obj))


async def _start_vc_tracking():
    from pyrogram import raw
    from pyrogram.handlers import RawUpdateHandler; from Sarkar_music.utils.database import get_assistant
    await asyncio.sleep(5)
    try:
        from Sarkar_music import userbot
        for attr in ("one", "two", "three", "four", "five"):
            ub = getattr(userbot, attr, None)
            if ub is not None:
                ub.add_handler(RawUpdateHandler(_ub_vc_raw_handler), group=-99)
    except Exception:
        pass

    while not await asyncio.sleep(2):
        try:
            monitored = set(await get_active_chats()) | set(_ACTIVE_VC_CHATS)
            for chat_id in list(monitored):
                try:
                    ub = await get_assistant(chat_id)
                    if not ub:
                        continue
                    peer = await ub.resolve_peer(chat_id)
                    if not isinstance(peer, raw.types.InputPeerChannel):
                        continue
                    full = await ub.invoke(raw.functions.channels.GetFullChannel(channel=peer))
                    call = getattr(getattr(full, "full_chat", None), "call", None)
                    if not call:
                        _ACTIVE_VC_CHATS.discard(chat_id)
                        _VC_SEEN_USERS.pop(chat_id, None)
                        continue
                    _CALL_TO_CHAT[call.id] = chat_id
                    res = await ub.invoke(raw.functions.phone.GetGroupParticipants(call=call, ids=[], sources=[], offset="", limit=100))
                    users_map = {u.id: u for u in (getattr(res, "users", []) or [])}
                    ub_id = getattr(getattr(ub, "me", None), "id", None)
                    bot_id = getattr(app, "id", None)
                    curr = set()
                    for p in getattr(res, "participants", []) or []:
                        pr = getattr(p, "peer", None)
                        if isinstance(pr, raw.types.PeerUser):
                            uid = pr.user_id
                            if uid not in (ub_id, bot_id):
                                curr.add(uid)
                    if chat_id not in _VC_SEEN_USERS:
                        _VC_SEEN_USERS[chat_id] = curr
                        continue
                    prev = _VC_SEEN_USERS[chat_id]
                    for uid in curr - prev:
                        asyncio.create_task(_send_vc_member_alert(chat_id, uid, "join", users_map.get(uid)))
                    for uid in prev - curr:
                        asyncio.create_task(_send_vc_member_alert(chat_id, uid, "left", users_map.get(uid)))
                    _VC_SEEN_USERS[chat_id] = curr
                except Exception:
                    continue
        except Exception:
            continue


asyncio.create_task(_start_vc_tracking())
