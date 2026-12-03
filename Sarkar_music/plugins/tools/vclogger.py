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


_KNOWN_PARTICIPANTS = {}
_KNOWN_CHATS = {}
_WATCHED_CHATS = set()
_CALL_TO_CHAT = {}
_RECENT_VC_EVENTS = {}
_TRACKED_ASSISTANTS = []
_VC_POLLER_STARTED = False
_LAST_DIALOG_SCAN = 0.0


def _detect_btn_emoji_attr():
    import inspect
    from pyrogram.types import InlineKeyboardButton
    params = inspect.signature(InlineKeyboardButton.__init__).parameters
    if "icon_custom_emoji_id" in params:
        return "icon_custom_emoji_id", True
    if "custom_emoji_id" in params:
        return "custom_emoji_id", False
    return None, True


def _apply_btn_emoji(kw, emoji_id):
    attr, as_str = _detect_btn_emoji_attr()
    if attr and emoji_id:
        kw[attr] = str(emoji_id) if as_str else int(emoji_id)
    return kw


def _make_add_btn():
    from pyrogram.types import InlineKeyboardButton
    url = f"https://t.me/{app.username}?startgroup=true&admin=change_info+delete_messages+restrict_members+invite_users+pin_messages+manage_video_chats+promote_members+manage_chat"
    kw = {"text": "ᴀᴅᴅ ᴍᴇ", "url": url, "style": ButtonStyle.PRIMARY}
    _apply_btn_emoji(kw, "5116296632203216188")
    return InlineKeyboardButton(**kw)


def _make_join_vc_btn(chat_id, style=ButtonStyle.SUCCESS):
    from pyrogram.types import InlineKeyboardButton
    clean_id = str(chat_id).replace("-100", "").lstrip("-")
    vc_link = f"https://t.me/c/{clean_id}/1?videochat"
    kw = {"text": "ᴊᴏɪɴ ᴠᴄ", "url": vc_link, "style": style}
    _apply_btn_emoji(kw, "5134202243486057363")
    return InlineKeyboardButton(**kw)


def _admin_add_markup():
    from pyrogram.types import InlineKeyboardMarkup
    return InlineKeyboardMarkup([[_make_add_btn()]])


def _norm_chat_id(raw_val):
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    if s.startswith("-100") and s[4:].isdigit():
        return int(s)
    if s.startswith("-") and s[1:].isdigit():
        return int(s)
    if s.isdigit():
        return int(f"-100{s}")
    return None


def _extract_vc_chat_id(update, chats):
    if getattr(update, "chat_id", None):
        cid = _norm_chat_id(update.chat_id)
        if cid:
            return cid
    peer = getattr(update, "peer", None)
    if peer:
        if getattr(peer, "channel_id", None):
            cid = _norm_chat_id(peer.channel_id)
            if cid:
                return cid
        if getattr(peer, "chat_id", None):
            return -abs(int(peer.chat_id))
    for k, chat_obj in (chats or {}).items():
        cid = _norm_chat_id(getattr(chat_obj, "id", None) or k)
        if cid:
            return cid
    call_id = getattr(getattr(update, "call", None), "id", None)
    if call_id and int(call_id) in _CALL_TO_CHAT:
        return _CALL_TO_CHAT[int(call_id)]
    return None


@app.on_message(filters.group, group=-97)
async def _track_active_group(client, message: Message):
    cid = message.chat.id
    _WATCHED_CHATS.add(cid)
    if getattr(message.chat, "title", None):
        _KNOWN_CHATS[cid] = message.chat.title


async def _prime_chat_vc(chat_id):
    try:
        from Sarkar_music.utils.database import get_assistant
        ub = await get_assistant(chat_id)
        if ub:
            await _sync_chat_vc(ub, chat_id, _KNOWN_CHATS.get(chat_id), is_fresh_vc=True)
    except Exception:
        pass


@app.on_message(filters.video_chat_started & filters.group)
async def vc_started_handler(client, message: Message):
    cid = message.chat.id
    _WATCHED_CHATS.add(cid)
    if getattr(message.chat, "title", None):
        _KNOWN_CHATS[cid] = message.chat.title
    _KNOWN_PARTICIPANTS[cid] = set()
    asyncio.create_task(_prime_chat_vc(cid))
    if not await is_vclog_enabled(cid):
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
    cid = message.chat.id
    _KNOWN_PARTICIPANTS.pop(cid, None)
    if not await is_vclog_enabled(cid):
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
    cid = message.chat.id
    _WATCHED_CHATS.add(cid)
    _KNOWN_PARTICIPANTS.setdefault(cid, set())
    asyncio.create_task(_prime_chat_vc(cid))
    if not await is_vclog_enabled(cid):
        return
    if not message.video_chat_members_invited:
        return
    users = message.video_chat_members_invited.users or []
    if not users:
        return
    inviter = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    invited = ", ".join(u.mention for u in users[:5])
    try:
        markup = InlineKeyboardMarkup([[_make_join_vc_btn(cid, ButtonStyle.SUCCESS), _make_add_btn()]])
        await message.reply_text(
            f"<blockquote><emoji id=\"{_VC_EMOJI_ID}\">🎧</emoji> <b>{inviter}</b> ɪɴᴠɪᴛᴇᴅ <b>{invited}</b> ᴛᴏ ᴠᴄ.</blockquote>",
            reply_markup=markup,
        )
    except Exception:
        pass


async def _dispatch_vc_alert(assistant, chat_id, user_id, event_type, users_cache=None):
    import html
    import time
    from pyrogram.types import InlineKeyboardMarkup
    import config

    chat_id = int(chat_id)
    user_id = int(user_id)
    logger_id = getattr(config, "LOGGER_ID", None)
    if logger_id and chat_id == int(logger_id):
        return
    bot_id = getattr(app, "id", None)
    if bot_id and user_id == int(bot_id):
        return

    now = time.monotonic()
    key = (event_type, chat_id, user_id)
    if now - _RECENT_VC_EVENTS.get(key, 0.0) < 2.5:
        return
    _RECENT_VC_EVENTS[key] = now

    if not await is_vclog_enabled(chat_id):
        return

    user_name = None
    username = None
    if users_cache and user_id in users_cache:
        u = users_cache[user_id]
        first = getattr(u, "first_name", "") or ""
        last = getattr(u, "last_name", "") or ""
        user_name = f"{first} {last}".strip() or None
        username = getattr(u, "username", None)

    if not user_name or username is None:
        for client_obj in (assistant, app):
            try:
                tg_u = await client_obj.get_users(user_id)
                if not user_name:
                    first = getattr(tg_u, "first_name", "") or ""
                    last = getattr(tg_u, "last_name", "") or ""
                    user_name = f"{first} {last}".strip() or None
                if username is None:
                    username = getattr(tg_u, "username", None)
                if user_name:
                    break
            except Exception:
                continue

    user_name = user_name or f"User {user_id}"
    group_title = _KNOWN_CHATS.get(chat_id)
    if not group_title:
        try:
            chat_obj = await app.get_chat(chat_id)
            group_title = getattr(chat_obj, "title", None) or "Group"
            _KNOWN_CHATS[chat_id] = group_title
        except Exception:
            group_title = "Group"

    safe_name = html.escape(user_name)
    safe_group = html.escape(group_title)
    mention = f"<a href=\"tg://user?id={user_id}\">{safe_name}</a>"
    uname_txt = f"@{html.escape(username)}" if username else "None"

    if event_type == "join":
        markup = InlineKeyboardMarkup([[_make_join_vc_btn(chat_id, ButtonStyle.SUCCESS)]])
        txt = (
            f"<blockquote><emoji id=\"5134202243486057363\">🎧</emoji> <b>ᴜsᴇʀ ᴊᴏɪɴᴇᴅ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
            f"<b>• ɴᴀᴍᴇ :</b> {mention}\n"
            f"<b>• ɪᴅ :</b> <code>{user_id}</code>\n"
            f"<b>• ᴜsᴇʀɴᴀᴍᴇ :</b> {uname_txt}\n"
            f"<b>• ɢʀᴏᴜᴘ :</b> {safe_group}</blockquote>"
        )
    else:
        markup = InlineKeyboardMarkup([[_make_join_vc_btn(chat_id, ButtonStyle.PRIMARY)]])
        txt = (
            f"<blockquote><emoji id=\"5929509352095354418\">🌙</emoji> <b>ᴜsᴇʀ ʟᴇꜰᴛ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>\n\n"
            f"<b>• ɴᴀᴍᴇ :</b> {mention}\n"
            f"<b>• ɪᴅ :</b> <code>{user_id}</code>\n"
            f"<b>• ᴜsᴇʀɴᴀᴍᴇ :</b> {uname_txt}\n"
            f"<b>• ɢʀᴏᴜᴘ :</b> {safe_group}</blockquote>"
        )

    try:
        sent = await app.send_message(chat_id, txt, reply_markup=markup, disable_web_page_preview=True)
        asyncio.create_task(_auto_delete(sent, 20))
    except Exception:
        pass


async def _fetch_vc_participants(assistant, input_call):
    from pyrogram import raw
    ids = set()
    users_map = {}
    offset = ""
    while True:
        res = await assistant.invoke(raw.functions.phone.GetGroupParticipants(call=input_call, ids=[], sources=[], offset=offset, limit=100))
        for u in getattr(res, "users", []) or []:
            users_map[int(u.id)] = u
        batch = getattr(res, "participants", []) or []
        if not batch:
            break
        for p in batch:
            uid = getattr(getattr(p, "peer", None), "user_id", None)
            if uid:
                ids.add(int(uid))
        next_offset = getattr(res, "next_offset", None)
        if not next_offset or next_offset == offset or len(batch) < 100:
            break
        offset = next_offset
    return ids, users_map


async def _sync_chat_vc(assistant, chat_id, group_title=None, is_fresh_vc=False):
    from pyrogram import raw
    import config
    chat_id = int(chat_id)
    logger_id = getattr(config, "LOGGER_ID", None)
    if logger_id and chat_id == int(logger_id):
        return
    if group_title:
        _KNOWN_CHATS[chat_id] = group_title
    try:
        peer = await assistant.resolve_peer(chat_id)
        if not isinstance(peer, raw.types.InputPeerChannel):
            return
        full_chat = await assistant.invoke(raw.functions.channels.GetFullChannel(channel=peer))
        call = getattr(full_chat.full_chat, "call", None)
        if not call:
            prev_ids = _KNOWN_PARTICIPANTS.pop(chat_id, None)
            if prev_ids:
                for uid in prev_ids:
                    asyncio.create_task(_dispatch_vc_alert(assistant, chat_id, uid, "left"))
            return
        _CALL_TO_CHAT[int(call.id)] = chat_id
        input_call = raw.types.InputGroupCall(id=call.id, access_hash=call.access_hash)
        current_ids, users_map = await _fetch_vc_participants(assistant, input_call)
        prev_ids = _KNOWN_PARTICIPANTS.get(chat_id)
        if prev_ids is None:
            _KNOWN_PARTICIPANTS[chat_id] = current_ids
            if is_fresh_vc:
                for uid in current_ids:
                    asyncio.create_task(_dispatch_vc_alert(assistant, chat_id, uid, "join", users_map))
            return
        joined_ids = current_ids - prev_ids
        left_ids = prev_ids - current_ids
        _KNOWN_PARTICIPANTS[chat_id] = current_ids
        for uid in joined_ids:
            asyncio.create_task(_dispatch_vc_alert(assistant, chat_id, uid, "join", users_map))
        for uid in left_ids:
            asyncio.create_task(_dispatch_vc_alert(assistant, chat_id, uid, "left", users_map))
    except Exception:
        pass


async def _on_ub_raw_vc_update(client, update, users, chats):
    from pyrogram import raw
    for _, chat_obj in (chats or {}).items():
        cid = _norm_chat_id(getattr(chat_obj, "id", None))
        title = getattr(chat_obj, "title", None)
        if cid:
            _WATCHED_CHATS.add(cid)
            if title:
                _KNOWN_CHATS[cid] = title

    if isinstance(update, raw.types.UpdateGroupCall):
        cid = _extract_vc_chat_id(update, chats)
        call_id = getattr(getattr(update, "call", None), "id", None)
        if cid and call_id:
            _CALL_TO_CHAT[int(call_id)] = cid
        if cid:
            _WATCHED_CHATS.add(cid)
            asyncio.create_task(_sync_chat_vc(client, cid))
        return

    if not isinstance(update, raw.types.UpdateGroupCallParticipants):
        return

    cid = _extract_vc_chat_id(update, chats)
    call_id = getattr(getattr(update, "call", None), "id", None)
    if not cid and call_id:
        cid = _CALL_TO_CHAT.get(int(call_id))
    if not cid:
        return
    if call_id:
        _CALL_TO_CHAT[int(call_id)] = cid
    _WATCHED_CHATS.add(cid)

    active_set = _KNOWN_PARTICIPANTS.setdefault(cid, set())
    for p in getattr(update, "participants", []) or []:
        uid = getattr(getattr(p, "peer", None), "user_id", None)
        if not uid:
            continue
        uid = int(uid)
        if bool(getattr(p, "left", False)):
            if uid in active_set:
                active_set.discard(uid)
                asyncio.create_task(_dispatch_vc_alert(client, cid, uid, "left", users))
        else:
            if uid not in active_set:
                active_set.add(uid)
                asyncio.create_task(_dispatch_vc_alert(client, cid, uid, "join", users))


async def _refresh_watched_dialogs():
    for assistant in list(_TRACKED_ASSISTANTS):
        try:
            async for dialog in assistant.get_dialogs():
                chat = getattr(dialog, "chat", None)
                if not chat:
                    continue
                cid = int(chat.id)
                ctype = str(getattr(chat, "type", "")).lower()
                if "supergroup" in ctype or "channel" in ctype:
                    _WATCHED_CHATS.add(cid)
                    title = getattr(chat, "title", None)
                    if title:
                        _KNOWN_CHATS[cid] = title
        except Exception:
            pass


async def _vc_poller_loop():
    global _VC_POLLER_STARTED, _LAST_DIALOG_SCAN
    import time
    from Sarkar_music.utils.database import get_assistant
    sem = asyncio.Semaphore(12)

    async def _bounded_sync(cid):
        async with sem:
            try:
                ub = await get_assistant(cid)
                if not ub and _TRACKED_ASSISTANTS:
                    ub = _TRACKED_ASSISTANTS[0]
                if ub:
                    await _sync_chat_vc(ub, cid, _KNOWN_CHATS.get(cid))
            except Exception:
                pass

    try:
        while True:
            now = time.monotonic()
            if now - _LAST_DIALOG_SCAN > 45.0:
                _LAST_DIALOG_SCAN = now
                asyncio.create_task(_refresh_watched_dialogs())
            try:
                active = set(await get_active_chats())
            except Exception:
                active = set()
            targets = list(active | set(_WATCHED_CHATS) | set(_KNOWN_PARTICIPANTS.keys()))
            if targets:
                await asyncio.gather(*[_bounded_sync(cid) for cid in targets], return_exceptions=True)
            await asyncio.sleep(1.2)
    finally:
        _VC_POLLER_STARTED = False


async def _init_vc_notifier():
    global _VC_POLLER_STARTED
    from pyrogram.handlers import RawUpdateHandler
    await asyncio.sleep(4)
    try:
        from Sarkar_music import userbot
        for attr in ("one", "two", "three", "four", "five"):
            ub = getattr(userbot, attr, None)
            if ub is not None and ub not in _TRACKED_ASSISTANTS:
                _TRACKED_ASSISTANTS.append(ub)
                ub.add_handler(RawUpdateHandler(_on_ub_raw_vc_update), group=-99)
    except Exception:
        pass
    if not _VC_POLLER_STARTED and _TRACKED_ASSISTANTS:
        _VC_POLLER_STARTED = True
        asyncio.create_task(_vc_poller_loop())


asyncio.create_task(_init_vc_notifier())
