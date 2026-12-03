# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import asyncio
import html
import inspect
import re
import time

from pyrogram import Client, enums, filters
from pyrogram.enums import ChatMemberStatus
from pyrogram.handlers import RawUpdateHandler
from pyrogram.raw import functions, types
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from Sarkar_music import LOGGER, app, userbot
from Sarkar_music.utils.database import get_active_chats, get_assistant

AUTO_DELETE_SECONDS = 20
GREEN_STYLE = getattr(getattr(enums, "ButtonStyle", None), "SUCCESS", "success")
PRIMARY_STYLE = getattr(getattr(enums, "ButtonStyle", None), "PRIMARY", "primary")

# Har VC button ke liye custom premium emoji IDs
VC_EMOJI_IDS = {
    "join_vc": "5134202243486057363",
    "add_me": "5116296632203216188",
}

VC_HEADER_EMOJI_ID = "5134202243486057363"
VC_LEAVE_EMOJI_ID = "5929509352095354418"

_known_participants: dict[int, set[int]] = {}
_known_chats: dict[int, str] = {}
_active_vc_chats: set[int] = set()
_call_to_chat_id: dict[int, int] = {}
_recent_alerts: dict[tuple[str, int, int], float] = {}
_admin_cache: dict[int, tuple[bool, float]] = {}
_vclog_cache: dict[int, tuple[bool, float]] = {}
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


async def _delete_after_delay(message, delay: int = AUTO_DELETE_SECONDS):
    await asyncio.sleep(delay)
    try:
        await message.delete()
    except Exception:
        pass


async def _is_vclog_enabled(chat_id: int) -> bool:
    now = time.monotonic()
    cached = _vclog_cache.get(chat_id)
    if cached and (now - cached[1]) < 20.0:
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
    if cached and (now - cached[1]) < 45.0:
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

    ub_id = getattr(getattr(assistant, "me", None), "id", None)
    if ub_id and user_id == int(ub_id):
        return

    if not await _is_vclog_enabled(chat_id):
        return

    if not await _is_bot_admin_in_gc(bot, chat_id):
        return

    now = time.monotonic()
    key = (event_type, chat_id, user_id)
    if now - _recent_alerts.get(key, 0.0) < 2.5:
        return
    _recent_alerts[key] = now

    user_name = None
    username = None

    if users_cache and user_id in users_cache:
        u = users_cache[user_id]
        first = getattr(u, "first_name", "") or ""
        last = f" {getattr(u, 'last_name', '')}" if getattr(u, "last_name", None) else ""
        user_name = f"{first}{last}".strip() or None
        username = getattr(u, "username", None)

    if not user_name or username is None:
        for client_obj in (assistant, bot):
            try:
                tg_user = await client_obj.get_users(user_id)
                if not user_name:
                    first = getattr(tg_user, "first_name", "") or ""
                    last = f" {getattr(tg_user, 'last_name', '')}" if getattr(tg_user, "last_name", None) else ""
                    user_name = f"{first}{last}".strip() or None
                if username is None:
                    username = getattr(tg_user, "username", None)
                if user_name:
                    break
            except Exception:
                continue

    user_name = user_name or f"User {user_id}"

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
        sent_msg = await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
        asyncio.create_task(_delete_after_delay(sent_msg, AUTO_DELETE_SECONDS))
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
            _known_participants[chat_id] = current_ids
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
        _known_participants[chat_id] = current_ids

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
    if cid not in _active_vc_chats and (now - _last_probe_at.get(cid, 0.0)) > 15.0:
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
        return await message.reply_text(f"<b>❖ ᴠᴄ ʟᴏɢɢᴇʀ :</b> <code>{curr}</code>\n<b>ᴜsᴀɢᴇ :</b> <code>/vclog on</code> | <code>/vclog off</code>")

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
            if now - _last_dialog_scan > 15.0:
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
            await asyncio.sleep(1.5)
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
        await asyncio.sleep(3)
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
_CALL_TO_CHAT = {}
_RECENT_VC_EVENTS = {}
_VCLOG_CACHE = {}
_TRACKED_ASSISTANTS = []
_VC_POLLER_STARTED = False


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


async def _fast_vclog_enabled(chat_id):
    import time
    now = time.monotonic()
    cached = _VCLOG_CACHE.get(chat_id)
    if cached and (now - cached[1]) < 20.0:
        return cached[0]
    try:
        val = bool(await is_vclog_enabled(chat_id))
    except Exception:
        val = True
    _VCLOG_CACHE[chat_id] = (val, now)
    return val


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


@app.on_message(filters.video_chat_started & filters.group)
async def vc_started_handler(client, message: Message):
    cid = message.chat.id
    if getattr(message.chat, "title", None):
        _KNOWN_CHATS[cid] = message.chat.title
    _KNOWN_PARTICIPANTS[cid] = set()
    asyncio.create_task(_sync_chat_vc_by_id(cid))
    if not await _fast_vclog_enabled(cid):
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
    if not await _fast_vclog_enabled(cid):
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
    if getattr(message.chat, "title", None):
        _KNOWN_CHATS[cid] = message.chat.title
    asyncio.create_task(_sync_chat_vc_by_id(cid))
    if not await _fast_vclog_enabled(cid):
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
    ub_id = getattr(getattr(assistant, "me", None), "id", None)
    if ub_id and user_id == int(ub_id):
        return

    now = time.monotonic()
    key = (event_type, chat_id, user_id)
    if now - _RECENT_VC_EVENTS.get(key, 0.0) < 2.5:
        return
    _RECENT_VC_EVENTS[key] = now

    if not await _fast_vclog_enabled(chat_id):
        return

    user_name = None
    username = None
    if users_cache and user_id in users_cache:
        u = users_cache[user_id]
        first = getattr(u, "first_name", "") or ""
        last = getattr(u, "last_name", "") or ""
        user_name = f"{first} {last}".strip() or None
        username = getattr(u, "username", None)

    if not user_name:
        for client_obj in (assistant, app):
            try:
                tg_u = await client_obj.get_users(user_id)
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


async def _fetch_all_vc_users(assistant, input_call):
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


async def _sync_chat_vc(assistant, chat_id, group_title=None):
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
        current_ids, users_map = await _fetch_all_vc_users(assistant, input_call)
        prev_ids = _KNOWN_PARTICIPANTS.get(chat_id)
        if prev_ids is None:
            _KNOWN_PARTICIPANTS[chat_id] = current_ids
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


async def _sync_chat_vc_by_id(chat_id):
    if _TRACKED_ASSISTANTS:
        await _sync_chat_vc(_TRACKED_ASSISTANTS[0], chat_id, _KNOWN_CHATS.get(chat_id))


async def _scan_all_assistant_dialogs(assistant):
    try:
        async for dialog in assistant.get_dialogs():
            chat = getattr(dialog, "chat", None)
            if not chat:
                continue
            cid = int(chat.id)
            ctype = str(getattr(chat, "type", "")).lower()
            if "supergroup" in ctype or "channel" in ctype:
                title = getattr(chat, "title", None) or "Group"
                _KNOWN_CHATS[cid] = title
                await _sync_chat_vc(assistant, cid, title)
                await asyncio.sleep(0.05)
    except Exception:
        pass


async def _on_ub_raw_vc_update(client, update, users, chats):
    from pyrogram import raw
    for _, chat_obj in (chats or {}).items():
        cid = _norm_chat_id(getattr(chat_obj, "id", None))
        title = getattr(chat_obj, "title", None)
        if cid and title:
            _KNOWN_CHATS[cid] = title

    if isinstance(update, raw.types.UpdateGroupCall):
        cid = _extract_vc_chat_id(update, chats)
        call_id = getattr(getattr(update, "call", None), "id", None)
        if cid and call_id:
            _CALL_TO_CHAT[int(call_id)] = cid
        if cid:
            asyncio.create_task(_sync_chat_vc(client, cid))
        return

    if not isinstance(update, raw.types.UpdateGroupCallParticipants):
        return

    cid = _extract_vc_chat_id(update, chats)
    call_id = getattr(getattr(update, "call", None), "id", None)
    if not cid and call_id:
        cid = _CALL_TO_CHAT.get(int(call_id))
    if not cid:
        await _scan_all_assistant_dialogs(client)
        if call_id:
            cid = _CALL_TO_CHAT.get(int(call_id))
    if not cid:
        return
    if call_id:
        _CALL_TO_CHAT[int(call_id)] = cid

    active_set = _KNOWN_PARTICIPANTS.setdefault(cid, set())
    for p in getattr(update, "participants", []) or []:
        uid = getattr(getattr(p, "peer", None), "user_id", None)
        if not uid:
            continue
        uid = int(uid)
        if bool(getattr(p, "left", False)):
            active_set.discard(uid)
            asyncio.create_task(_dispatch_vc_alert(client, cid, uid, "left", users))
        else:
            if uid not in active_set:
                active_set.add(uid)
                asyncio.create_task(_dispatch_vc_alert(client, cid, uid, "join", users))


async def _vc_poller_loop():
    global _VC_POLLER_STARTED
    try:
        while True:
            for assistant in list(_TRACKED_ASSISTANTS):
                await _scan_all_assistant_dialogs(assistant)
            await asyncio.sleep(2.0)
    finally:
        _VC_POLLER_STARTED = False


async def _init_vc_notifier():
    global _VC_POLLER_STARTED
    from pyrogram.handlers import RawUpdateHandler
    while True:
        await asyncio.sleep(3)
        try:
            from Sarkar_music import userbot
            for attr in ("one", "two", "three", "four", "five"):
                ub = getattr(userbot, attr, None)
                if ub is not None and getattr(ub, "is_connected", False) and ub not in _TRACKED_ASSISTANTS:
                    _TRACKED_ASSISTANTS.append(ub)
                    ub.add_handler(RawUpdateHandler(_on_ub_raw_vc_update), group=-99)
                    try:
                        LOGGER(__name__).info(f"[VCLOG] Attached VC listener to userbot.{attr}")
                    except Exception:
                        pass
        except Exception:
            pass
        if _TRACKED_ASSISTANTS and not _VC_POLLER_STARTED:
            _VC_POLLER_STARTED = True
            asyncio.create_task(_vc_poller_loop())


asyncio.create_task(_init_vc_notifier())
