import asyncio
import html
import inspect
import re
import time

from pyrogram import Client, enums, filters
from pyrogram.enums import ChatMemberStatus
from pyrogram.raw import functions, types
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from Sarkar_music import LOGGER, app, userbot
from Sarkar_music.utils.database import get_active_chats, get_assistant

GREEN_STYLE = getattr(getattr(enums, "ButtonStyle", None), "SUCCESS", "success")
PRIMARY_STYLE = getattr(getattr(enums, "ButtonStyle", None), "PRIMARY", "primary")

VC_EMOJI_IDS = {
    "join_vc": "5134202243486057363",
    "add_me": "5116296632203216188",
}

VC_HEADER_EMOJI_ID = "6325708780797432188"
VC_LEAVE_EMOJI_ID = "6325697493623378163"

# State tracking: strictly prevents duplicate join/left alerts across raw updates & poller
_known_participants: dict[int, set[int]] = {}
_member_last_event: dict[tuple[int, int], tuple[str, float]] = {}  # (chat_id, user_id) -> ("join"|"left", ts)
_chat_locks: dict[int, asyncio.Lock] = {}

_known_chats: dict[int, str] = {}
_active_vc_chats: set[int] = set()
_call_to_chat_id: dict[int, int] = {}
_admin_cache: dict[int, tuple[bool, float]] = {}
_vclog_cache: dict[int, tuple[bool, float]] = {}
_user_info_cache: dict[int, tuple[str, str | None, float]] = {}
_last_probe_at: dict[int, float] = {}
_tracked_assistants: list[Client] = []
_app: Client | None = app
_poller_started = False
_last_dialog_scan = 0.0

_SUPPORTED_BTN_ATTRS = None
_HAS_BTN_STYLE = "style" in inspect.signature(InlineKeyboardButton.__init__).parameters
_NORMAL_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\uFE0F\u20E3"
    "]+",
    flags=re.UNICODE,
)


def _get_chat_lock(chat_id: int) -> asyncio.Lock:
    lock = _chat_locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _chat_locks[chat_id] = lock
    return lock


def _detect_btn_emoji_attrs():
    global _SUPPORTED_BTN_ATTRS
    if _SUPPORTED_BTN_ATTRS is not None:
        return _SUPPORTED_BTN_ATTRS
    attrs = []
    init_fn = getattr(InlineKeyboardButton, "__init__", None)
    varnames = getattr(getattr(init_fn, "__code__", None), "co_varnames", ())
    for name in ("icon_custom_emoji_id", "custom_emoji_id"):
        if name in varnames:
            attrs.append(name)
    _SUPPORTED_BTN_ATTRS = tuple(attrs)
    return _SUPPORTED_BTN_ATTRS


def _has_valid_emoji_id(key: str) -> bool:
    raw_id = VC_EMOJI_IDS.get(key)
    if raw_id is None:
        return False
    return bool(str(raw_id).strip().isdigit())


def _clean_text(text: str) -> str:
    cleaned = _NORMAL_EMOJI_RE.sub("", str(text)).strip()
    return re.sub(r"\s{2,}", " ", cleaned)


def _btn_text(text: str, key: str) -> str:
    cleaned = _clean_text(text)
    if _has_valid_emoji_id(key):
        return cleaned if cleaned else " "
    return cleaned


def _btn_emoji_kwargs(key: str):
    if not _has_valid_emoji_id(key):
        return {}
    s_id = str(VC_EMOJI_IDS.get(key)).strip()
    for attr in _detect_btn_emoji_attrs():
        if attr == "icon_custom_emoji_id":
            return {attr: s_id}
        return {attr: int(s_id)}
    return {}


def _btn_style_kwargs(style_val):
    if not _HAS_BTN_STYLE:
        return {}
    if getattr(config, "BUTTON_COLOUR", True):
        return {"style": style_val}
    return {}


def _format_vc_event_text(
    event_type: str,
    user_name: str,
    user_id: int,
    username: str | None,
    group_title: str,
) -> str:
    safe_name = html.escape(_clean_text(user_name) or f"User {user_id}")
    safe_group = html.escape(_clean_text(group_title) or "Group")
    user_mention = f'<a href="tg://user?id={user_id}">{safe_name}</a>'
    username_line = f"@{html.escape(username)}" if username else "None"

    if event_type == "join":
        header = f'<emoji id="{VC_HEADER_EMOJI_ID}">🎧</emoji> <b>❖ ᴜꜱᴇʀ ᴊᴏɪɴᴇᴅ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ</b>'
        quote = "<b>ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴊᴏɪɴ</b>"
    else:
        header = f'<emoji id="{VC_LEAVE_EMOJI_ID}">🌙</emoji> <b>❖ ᴜꜱᴇʀ ʟᴇꜰᴛ ᴠᴄ ᴄʜᴀᴛ</b>'
        quote = "<b>ʟᴇꜰᴛ ᴛʜᴇ ᴠᴄ</b>"

    return (
        "<blockquote>"
        f"{header}\n"
        f"<b>❖ ᴜꜱᴇʀ:</b> {user_mention}\n"
        f"<b>❖ ᴜꜱᴇʀ ɪᴅ:</b> <code>{user_id}</code>\n"
        f"<b>❖ ᴜꜱᴇʀɴᴀᴍᴇ:</b> {username_line}\n"
        f"<b>❖ ɢʀᴏᴜᴩ:</b> {safe_group}\n"
        f"{quote}"
        "</blockquote>"
    )


def _add_me_button(bot_username: str | None = None, fallback_uid: int = 0) -> InlineKeyboardButton:
    add_bot_url = (
        f"https://t.me/{bot_username}?startgroup=true"
        "&admin=change_info+delete_messages+restrict_members+invite_users"
        "+pin_messages+manage_video_chats+promote_members+manage_chat"
        if bot_username
        else f"tg://user?id={fallback_uid}"
    )
    return InlineKeyboardButton(
        text=_btn_text("ᴀᴅᴅ ᴍᴇ", "add_me"),
        url=add_bot_url,
        **_btn_style_kwargs(PRIMARY_STYLE),
        **_btn_emoji_kwargs("add_me"),
    )


def _join_vc_button(chat_id: int) -> InlineKeyboardButton:
    clean_id = str(chat_id).replace("-100", "").lstrip("-")
    vc_link = f"https://t.me/c/{clean_id}/1?videochat"
    return InlineKeyboardButton(
        text=_btn_text("ᴊᴏɪɴ ᴠᴄ", "join_vc"),
        url=vc_link,
        **_btn_style_kwargs(GREEN_STYLE),
        **_btn_emoji_kwargs("join_vc"),
    )


def _format_vc_buttons(
    chat_id: int,
    user_id: int,
    bot_username: str | None = None,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                _join_vc_button(chat_id),
                _add_me_button(bot_username, user_id),
            ]
        ]
    )


def _normalize_channel_id(raw_val) -> int | None:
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


def _extract_call_id(update) -> int | None:
    call_obj = getattr(update, "call", None)
    call_id = getattr(call_obj, "id", None)
    return int(call_id) if call_id else None


def _extract_chat_id(update, chats: dict) -> int | None:
    if getattr(update, "chat_id", None):
        cid = _normalize_channel_id(update.chat_id)
        if cid:
            return cid

    peer = getattr(update, "peer", None)
    if peer:
        if getattr(peer, "channel_id", None):
            cid = _normalize_channel_id(peer.channel_id)
            if cid:
                return cid
        if getattr(peer, "chat_id", None):
            return -abs(int(peer.chat_id))

    if chats:
        for chat_key, chat_obj in chats.items():
            raw_id = getattr(chat_obj, "id", None) or chat_key
            cid = _normalize_channel_id(raw_id)
            if cid:
                return cid

    call_id = _extract_call_id(update)
    if call_id and call_id in _call_to_chat_id:
        return _call_to_chat_id[call_id]

    return None


async def _is_vclog_enabled(chat_id: int) -> bool:
    now = time.monotonic()
    cached = _vclog_cache.get(chat_id)
    if cached and (now - cached[1]) < 30.0:
        return cached[0]

    enabled = True
    try:
        from Sarkar_music.utils.database import is_vclog_enabled
        enabled = bool(await is_vclog_enabled(chat_id))
    except Exception:
        try:
            from Sarkar_music.core.mongo import mongodb
            doc = await mongodb.vclog.find_one({"chat_id": int(chat_id)})
            if doc is not None:
                enabled = bool(doc.get("enabled", True))
        except Exception:
            enabled = True

    _vclog_cache[chat_id] = (enabled, now)
    return enabled


async def _is_bot_admin_in_gc(bot: Client, chat_id: int) -> bool:
    logger_id = getattr(config, "LOGGER_ID", None)
    if logger_id and int(chat_id) == int(logger_id):
        return False

    now = time.monotonic()
    cached = _admin_cache.get(chat_id)
    if cached and (now - cached[1]) < 60.0:
        return cached[0]

    try:
        me = bot.me or await bot.get_me()
        member = await bot.get_chat_member(chat_id, me.id)
        status = getattr(member, "status", None)
        status_str = str(status).upper()
        is_adm = (
            status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
            or "ADMINISTRATOR" in status_str
            or "OWNER" in status_str
        )
    except Exception:
        is_adm = False

    _admin_cache[chat_id] = (is_adm, now)
    return is_adm


def _should_emit_event(chat_id: int, user_id: int, event_type: str) -> bool:
    """
    Guarantees exactly ONE message per join and ONE message per leave:
    - Blocks duplicate same-state events (e.g. join -> join or left -> left).
    - Blocks rapid jitter (< 1.5s) if Telegram sends conflicting packets.
    """
    now = time.monotonic()
    key = (int(chat_id), int(user_id))
    prev = _member_last_event.get(key)
    if prev is not None:
        prev_type, prev_ts = prev
        if prev_type == event_type:
            return False
        if (now - prev_ts) < 1.2:
            return False

    _member_last_event[key] = (event_type, now)
    return True


async def _resolve_user_details(
    assistant: Client,
    bot: Client,
    user_id: int,
    users_cache: dict | None = None,
) -> tuple[str, str | None]:
    now = time.monotonic()

    if users_cache and user_id in users_cache:
        u = users_cache[user_id]
        first = getattr(u, "first_name", "") or ""
        last = f" {getattr(u, 'last_name', '')}" if getattr(u, "last_name", None) else ""
        name = f"{first}{last}".strip()
        uname = getattr(u, "username", None)
        if name:
            _user_info_cache[user_id] = (name, uname, now)
            return name, uname

    cached = _user_info_cache.get(user_id)
    if cached and (now - cached[2]) < 300.0:
        return cached[0], cached[1]

    for client_obj in (assistant, bot):
        try:
            tg_user = await client_obj.get_users(user_id)
            first = getattr(tg_user, "first_name", "") or ""
            last = f" {getattr(tg_user, 'last_name', '')}" if getattr(tg_user, "last_name", None) else ""
            name = f"{first}{last}".strip() or f"User {user_id}"
            uname = getattr(tg_user, "username", None)
            _user_info_cache[user_id] = (name, uname, now)
            return name, uname
        except Exception:
            continue

    return f"User {user_id}", None


async def _dispatch_alert(
    assistant: Client,
    bot: Client,
    chat_id: int,
    group_title: str,
    user_id: int,
    event_type: str,
    users_cache: dict | None = None,
):
    chat_id = int(chat_id)
    user_id = int(user_id)

    me = bot.me or await bot.get_me()
    if getattr(me, "id", None) and user_id == int(me.id):
        return

    for tr_ub in _tracked_assistants:
        tr_id = getattr(getattr(tr_ub, "me", None), "id", None)
        if tr_id and user_id == int(tr_id):
            return

    if not await _is_vclog_enabled(chat_id):
        return

    if not await _is_bot_admin_in_gc(bot, chat_id):
        return

    if not _should_emit_event(chat_id, user_id, event_type):
        return

    user_name, username = await _resolve_user_details(assistant, bot, user_id, users_cache)

    if not group_title or group_title == "Group":
        group_title = _known_chats.get(chat_id) or "Group"
    if group_title == "Group":
        try:
            chat_obj = await bot.get_chat(chat_id)
            group_title = getattr(chat_obj, "title", None) or "Group"
        except Exception:
            pass

    _known_chats[chat_id] = group_title
    bot_username = getattr(me, "username", None)

    text = _format_vc_event_text(
        event_type=event_type,
        user_name=user_name,
        user_id=user_id,
        username=username,
        group_title=group_title,
    )
    reply_markup = _format_vc_buttons(
        chat_id=chat_id,
        user_id=user_id,
        bot_username=bot_username,
    )

    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        LOGGER(__name__).warning(f"[VC Alert] Send error in {chat_id}: {exc}")


async def _fetch_all_participants(
    assistant: Client,
    input_call: types.InputGroupCall,
) -> tuple[set[int], dict]:
    ids: set[int] = set()
    users_map: dict = {}
    offset = ""
    while True:
        res = await assistant.invoke(
            functions.phone.GetGroupParticipants(
                call=input_call,
                ids=[],
                sources=[],
                offset=offset,
                limit=100,
            )
        )
        for u in getattr(res, "users", []) or []:
            users_map[int(u.id)] = u

        batch = getattr(res, "participants", []) or []
        if not batch:
            break

        for p in batch:
            p_peer = getattr(p, "peer", None)
            uid = getattr(p_peer, "user_id", None)
            if uid:
                ids.add(int(uid))

        next_offset = getattr(res, "next_offset", None)
        if not next_offset or next_offset == offset or len(batch) < 100:
            break
        offset = next_offset
    return ids, users_map


async def _sync_chat_vc(
    assistant: Client,
    bot: Client,
    chat_id: int,
    group_title: str | None = None,
    announce_existing: bool = False,
):
    chat_id = int(chat_id)
    logger_id = getattr(config, "LOGGER_ID", None)
    if logger_id and chat_id == int(logger_id):
        return

    async with _get_chat_lock(chat_id):
        title = group_title or _known_chats.get(chat_id) or "Group"
        if group_title:
            _known_chats[chat_id] = title

        try:
            try:
                peer = await assistant.resolve_peer(chat_id)
            except Exception:
                chat_obj = await assistant.get_chat(chat_id)
                title = getattr(chat_obj, "title", None) or title
                _known_chats[chat_id] = title
                peer = await assistant.resolve_peer(chat_id)

            if not isinstance(peer, types.InputPeerChannel):
                return

            full_chat = await assistant.invoke(
                functions.channels.GetFullChannel(channel=peer)
            )
            call = getattr(full_chat.full_chat, "call", None)
            if not call:
                _active_vc_chats.discard(chat_id)
                prev_ids = _known_participants.pop(chat_id, None)
                if prev_ids:
                    for uid in prev_ids:
                        asyncio.create_task(
                            _dispatch_alert(
                                assistant=assistant,
                                bot=bot,
                                chat_id=chat_id,
                                group_title=title,
                                user_id=uid,
                                event_type="left",
                            )
                        )
                return

            _active_vc_chats.add(chat_id)
            call_id = int(call.id)
            _call_to_chat_id[call_id] = chat_id

            input_call = types.InputGroupCall(
                id=call.id,
                access_hash=call.access_hash,
            )
            current_ids, users_map = await _fetch_all_participants(assistant, input_call)

            prev_ids = _known_participants.get(chat_id)
            if prev_ids is None:
                _known_participants[chat_id] = set(current_ids)
                if announce_existing:
                    for uid in current_ids:
                        asyncio.create_task(
                            _dispatch_alert(
                                assistant=assistant,
                                bot=bot,
                                chat_id=chat_id,
                                group_title=title,
                                user_id=uid,
                                event_type="join",
                                users_cache=users_map,
                            )
                        )
                return

            joined_ids = current_ids - prev_ids
            left_ids = prev_ids - current_ids
            _known_participants[chat_id] = set(current_ids)

            for uid in joined_ids:
                asyncio.create_task(
                    _dispatch_alert(
                        assistant=assistant,
                        bot=bot,
                        chat_id=chat_id,
                        group_title=title,
                        user_id=uid,
                        event_type="join",
                        users_cache=users_map,
                    )
                )

            for uid in left_ids:
                asyncio.create_task(
                    _dispatch_alert(
                        assistant=assistant,
                        bot=bot,
                        chat_id=chat_id,
                        group_title=title,
                        user_id=uid,
                        event_type="left",
                        users_cache=users_map,
                    )
                )
        except Exception:
            pass


async def _sync_chat_by_id(chat_id: int, announce_existing: bool = False):
    bot = _app or app
    if not bot:
        return
    try:
        ub = await get_assistant(chat_id)
        if not ub and _tracked_assistants:
            ub = _tracked_assistants[0]
        if ub:
            await _sync_chat_vc(
                ub,
                bot,
                chat_id,
                _known_chats.get(chat_id),
                announce_existing=announce_existing,
            )
    except Exception:
        pass


@app.on_message(filters.group, group=-97)
async def _probe_group_vc(client, message: Message):
    cid = message.chat.id
    if getattr(message.chat, "title", None):
        _known_chats[cid] = message.chat.title
    now = time.monotonic()
    if cid not in _active_vc_chats and (now - _last_probe_at.get(cid, 0.0)) > 8.0:
        _last_probe_at[cid] = now
        asyncio.create_task(_sync_chat_by_id(cid))


@app.on_message(filters.video_chat_started & filters.group)
async def _on_vc_started(client, message: Message):
    cid = message.chat.id
    if getattr(message.chat, "title", None):
        _known_chats[cid] = message.chat.title
    _active_vc_chats.add(cid)
    _known_participants[cid] = set()
    asyncio.create_task(_sync_chat_by_id(cid, announce_existing=True))

    if not await _is_vclog_enabled(cid):
        return
    by = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    me = app.me or await app.get_me()
    markup = InlineKeyboardMarkup([[_add_me_button(getattr(me, "username", None))]])
    try:
        await message.reply_text(
            f'<blockquote><emoji id="{VC_HEADER_EMOJI_ID}">🔥</emoji> '
            f"<b>❖ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ sᴛᴀʀᴛᴇᴅ</b>\n\n<b>❖ ʙʏ :</b> {by}</blockquote>",
            reply_markup=markup,
        )
    except Exception:
        pass


@app.on_message(filters.video_chat_ended & filters.group)
async def _on_vc_ended(client, message: Message):
    cid = message.chat.id
    _active_vc_chats.discard(cid)
    _known_participants.pop(cid, None)

    if not await _is_vclog_enabled(cid):
        return
    by = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    dur = getattr(message.video_chat_ended, "duration", 0) or 0
    m, s = divmod(int(dur), 60)
    h, m = divmod(m, 60)
    dur_txt = f"{h}h {m}m {s}s" if h else (f"{m}m {s}s" if m else f"{s}s")
    me = app.me or await app.get_me()
    markup = InlineKeyboardMarkup([[_add_me_button(getattr(me, "username", None))]])
    try:
        await message.reply_text(
            f'<blockquote><emoji id="{VC_HEADER_EMOJI_ID}">🎺</emoji> '
            f"<b>❖ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴇɴᴅᴇᴅ</b>\n\n<b>❖ ʙʏ :</b> {by}\n"
            f"<b>❖ ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{dur_txt}</code></blockquote>",
            reply_markup=markup,
        )
    except Exception:
        pass


@app.on_message(filters.video_chat_members_invited & filters.group)
async def _on_vc_invited(client, message: Message):
    cid = message.chat.id
    if getattr(message.chat, "title", None):
        _known_chats[cid] = message.chat.title
    _active_vc_chats.add(cid)
    asyncio.create_task(_sync_chat_by_id(cid))

    if not await _is_vclog_enabled(cid):
        return
    if not message.video_chat_members_invited:
        return
    users = message.video_chat_members_invited.users or []
    if not users:
        return

    inviter = message.from_user.mention if message.from_user else "ᴀᴅᴍɪɴ"
    invited = ", ".join(u.mention for u in users[:5])
    me = app.me or await app.get_me()
    markup = _format_vc_buttons(cid, 0, getattr(me, "username", None))
    try:
        await message.reply_text(
            f'<blockquote><emoji id="{VC_HEADER_EMOJI_ID}">🎧</emoji> '
            f"<b>{inviter}</b> ɪɴᴠɪᴛᴇᴅ <b>{invited}</b> ᴛᴏ ᴠᴄ.</blockquote>",
            reply_markup=markup,
        )
    except Exception:
        pass


@app.on_message(filters.command("vclog") & filters.group)
async def _vclog_toggle_cmd(client, message: Message):
    cid = message.chat.id
    if message.from_user:
        member = await app.get_chat_member(cid, message.from_user.id)
        if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return
    args = message.command[1:] if len(message.command) > 1 else []
    if not args or args[0].lower() not in ("on", "off", "enable", "disable"):
        curr = "ON" if await _is_vclog_enabled(cid) else "OFF"
        return await message.reply_text(
            f"<b>❖ ᴠᴄ ʟᴏɢɢᴇʀ :</b> <code>{curr}</code>\n"
            f"<b>ᴜsᴀɢᴇ :</b> <code>/vclog on</code> | <code>/vclog off</code>"
        )

    state = args[0].lower() in ("on", "enable")
    _vclog_cache[cid] = (state, time.monotonic())
    try:
        from Sarkar_music.core.mongo import mongodb
        await mongodb.vclog.update_one(
            {"chat_id": int(cid)},
            {"$set": {"enabled": state}},
            upsert=True,
        )
    except Exception:
        pass
    await message.reply_text(f"<b>❖ ᴠᴄ ʟᴏɢɢᴇʀ :</b> <code>{'ENABLED' if state else 'DISABLED'}</code>")


async def _scan_assistant_dialogs():
    bot = _app or app
    if not bot:
        return
    seen_chats: set[int] = set()
    for assistant in list(_tracked_assistants):
        try:
            async for dialog in assistant.get_dialogs(limit=60):
                chat = getattr(dialog, "chat", None)
                if not chat:
                    continue
                cid = int(chat.id)
                if cid in seen_chats:
                    continue
                chat_type = str(getattr(chat, "type", "")).lower()
                if "supergroup" in chat_type or "channel" in chat_type:
                    seen_chats.add(cid)
                    title = getattr(chat, "title", None) or "Group"
                    _known_chats[cid] = title
                    await _sync_chat_vc(assistant, bot, cid, title)
                    await asyncio.sleep(0.05)
        except Exception:
            pass


async def _vc_poller_loop():
    global _poller_started, _last_dialog_scan
    sem = asyncio.Semaphore(12)

    async def _bounded_sync(cid: int):
        async with sem:
            await _sync_chat_by_id(cid)

    try:
        while True:
            now = time.monotonic()
            if now - _last_dialog_scan > 10.0:
                _last_dialog_scan = now
                asyncio.create_task(_scan_assistant_dialogs())

            try:
                playing = set(await get_active_chats())
            except Exception:
                playing = set()

            targets = list(_active_vc_chats | playing)
            if targets:
                await asyncio.gather(
                    *[_bounded_sync(cid) for cid in targets],
                    return_exceptions=True,
                )
            await asyncio.sleep(1.0)
    finally:
        _poller_started = False


def attach_vc_join_notifier(assistant_client: Client, main_bot: Client):
    global _app, _poller_started
    _app = main_bot

    if assistant_client not in _tracked_assistants:
        _tracked_assistants.append(assistant_client)

        @assistant_client.on_raw_update(group=-99)
        async def _on_raw_vc_update(client: Client, update, users: dict, chats: dict):
            bot = _app
            if not bot:
                return

            if chats:
                for _, chat_obj in chats.items():
                    cid = _normalize_channel_id(getattr(chat_obj, "id", None))
                    title = getattr(chat_obj, "title", None)
                    if cid:
                        _active_vc_chats.add(cid)
                        if title:
                            _known_chats[cid] = title

            if isinstance(update, types.UpdateGroupCall):
                cid = _extract_chat_id(update, chats)
                call_id = _extract_call_id(update)
                if cid and call_id:
                    _call_to_chat_id[call_id] = cid
                if cid:
                    _active_vc_chats.add(cid)
                    asyncio.create_task(
                        _sync_chat_vc(client, bot, cid, announce_existing=True)
                    )
                return

            if not isinstance(update, types.UpdateGroupCallParticipants):
                return

            cid = _extract_chat_id(update, chats)
            call_id = _extract_call_id(update)
            if not cid and call_id:
                cid = _call_to_chat_id.get(call_id)
            if not cid:
                await _scan_assistant_dialogs()
                if call_id:
                    cid = _call_to_chat_id.get(call_id)
            if not cid:
                return

            if call_id:
                _call_to_chat_id[call_id] = cid
            _active_vc_chats.add(cid)

            async with _get_chat_lock(cid):
                active_set = _known_participants.setdefault(cid, set())
                title = _known_chats.get(cid) or "Group"

                for participant in getattr(update, "participants", []) or []:
                    peer = getattr(participant, "peer", None)
                    uid = getattr(peer, "user_id", None)
                    if not uid:
                        continue
                    uid = int(uid)
                    left = bool(getattr(participant, "left", False))

                    if left:
                        active_set.discard(uid)
                        asyncio.create_task(
                            _dispatch_alert(
                                assistant=client,
                                bot=bot,
                                chat_id=cid,
                                group_title=title,
                                user_id=uid,
                                event_type="left",
                                users_cache=users,
                            )
                        )
                    else:
                        if uid not in active_set:
                            active_set.add(uid)
                            asyncio.create_task(
                                _dispatch_alert(
                                    assistant=client,
                                    bot=bot,
                                    chat_id=cid,
                                    group_title=title,
                                    user_id=uid,
                                    event_type="join",
                                    users_cache=users,
                                )
                            )

    try:
        loop = asyncio.get_running_loop()
        if not _poller_started:
            _poller_started = True
            loop.create_task(_vc_poller_loop())
    except RuntimeError:
        pass


async def _auto_attach_assistants():
    while True:
        await asyncio.sleep(2)
        try:
            for attr in ("one", "two", "three", "four", "five"):
                ub = getattr(userbot, attr, None)
                if (
                    ub is not None
                    and getattr(ub, "is_connected", False)
                    and ub not in _tracked_assistants
                ):
                    attach_vc_join_notifier(ub, app)
                    LOGGER(__name__).info(f"[VC Alert] Attached notifier to userbot.{attr}")
        except Exception:
            pass


asyncio.create_task(_auto_attach_assistants())
