# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

from pyrogram import filters
from pyrogram.types import InlineKeyboardMarkup, Message

import config
from Sarkar_music import LOGGER, YouTube, app
from Sarkar_music.core.call import (
    Sarkar,
    _is_autoplay_enabled,
    _record_history,
    _safe_gen_thumb,
    is_autoplay_busy,
)
from Sarkar_music.misc import db
from Sarkar_music.utils.database import get_loop
from Sarkar_music.utils.decorators import AdminRightsCheck
from Sarkar_music.utils.inline import close_markup, stream_markup
from Sarkar_music.utils.stream.autoclear import auto_clean
from config import BANNED_USERS


@app.on_message(
    filters.command(["skip", "cskip", "next", "cnext"]) & filters.group & ~BANNED_USERS
)
@AdminRightsCheck
async def skip(cli, message: Message, _, chat_id):
    if is_autoplay_busy(chat_id):
        return
    if not len(message.command) < 2:
        loop = await get_loop(chat_id)
        if loop != 0:
            return await message.reply_text(_["admin_8"])
        state = message.text.split(None, 1)[1].strip()
        if state.isnumeric():
            state = int(state)
            check = db.get(chat_id)
            if check:
                count = len(check)
                if count > 2:
                    count = int(count - 1)
                    if 1 <= state <= count:
                        for x in range(state):
                            popped = None
                            try:
                                popped = check.pop(0)
                            except:
                                return await message.reply_text(_["admin_12"])
                            if popped:
                                _record_history(
                                    chat_id,
                                    popped.get("vidid", ""),
                                    popped.get("title", ""),
                                )
                                try:
                                    await auto_clean(popped)
                                except Exception:
                                    pass
                            if not check:
                                try:
                                    await message.reply_text(
                                        text=_["admin_6"].format(
                                            message.from_user.mention,
                                            message.chat.title,
                                        ),
                                        reply_markup=close_markup(_),
                                    )
                                    await Sarkar.stop_stream(chat_id)
                                except:
                                    return
                                break
                    else:
                        return await message.reply_text(_["admin_11"].format(count))
                else:
                    return await message.reply_text(_["admin_10"])
            else:
                return await message.reply_text(_["queue_2"])
        else:
            return await message.reply_text(_["admin_9"])
    else:
        check = db.get(chat_id)
        popped = None
        try:
            popped = check.pop(0)
            if popped:
                _record_history(
                    chat_id, popped.get("vidid", ""), popped.get("title", "")
                )
                try:
                    await auto_clean(popped)
                except Exception:
                    pass
            if not check:
                if popped and await _is_autoplay_enabled(
                    chat_id, popped.get("chat_id")
                ):
                    played_ok = await Sarkar.trigger_autoplay(
                        chat_id=chat_id,
                        original_chat_id=popped.get("chat_id", chat_id),
                        popped=popped,
                        _=_,
                        reply_msg=message,
                    )
                    if played_ok:
                        return
                await message.reply_text(
                    text=_["admin_6"].format(
                        message.from_user.mention, message.chat.title
                    ),
                    reply_markup=close_markup(_),
                )
                try:
                    return await Sarkar.stop_stream(chat_id)
                except:
                    return
        except Exception as e:
            LOGGER(__name__).warning(f"Skip command error: {e}")
            try:
                await message.reply_text(
                    text=_["admin_6"].format(
                        message.from_user.mention, message.chat.title
                    ),
                    reply_markup=close_markup(_),
                )
                return await Sarkar.stop_stream(chat_id)
            except:
                return
    queued = check[0]["file"]
    title = (check[0]["title"]).title()
    user = check[0]["by"]
    streamtype = check[0]["streamtype"]
    videoid = check[0]["vidid"]
    status = True if str(streamtype) == "video" else None
    db[chat_id][0]["played"] = 0
    exis = (check[0]).get("old_dur")
    if exis:
        db[chat_id][0]["dur"] = exis
        db[chat_id][0]["seconds"] = check[0]["old_second"]
        db[chat_id][0]["speed_path"] = None
        db[chat_id][0]["speed"] = 1.0
    if "live_" in queued:
        n, link = await YouTube.video(videoid, True)
        if n == 0:
            return await message.reply_text(_["admin_7"].format(title))
        try:
            await Sarkar.skip_stream(chat_id, link, video=status)
        except:
            return await message.reply_text(_["call_6"])
        button = stream_markup(_, chat_id)
        img = await _safe_gen_thumb(videoid)
        cap = _["stream_1"].format(
            f"https://t.me/{app.username}?start=info_{videoid}",
            title[:23],
            check[0]["dur"],
            user,
        )
        try:
            run = await message.reply_photo(
                photo=img,
                caption=cap,
                reply_markup=InlineKeyboardMarkup(button),
            )
        except Exception:
            run = await message.reply_photo(
                photo=config.STREAM_IMG_URL,
                caption=cap,
                reply_markup=InlineKeyboardMarkup(button),
            )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "tg"
    elif "vid_" in queued:
        mystic = await message.reply_text(_["call_7"])
        try:
            file_path, direct = await YouTube.download(
                videoid,
                mystic,
                videoid=True,
                video=status,
            )
        except Exception as e:
            LOGGER(__name__).warning(f"Skip download error: {e}")
            return await mystic.edit_text(_["call_6"])
        if not file_path:
            return await mystic.edit_text(_["call_6"])
        db[chat_id][0]["file"] = file_path
        try:
            await Sarkar.skip_stream(chat_id, file_path, video=status)
        except Exception as e:
            LOGGER(__name__).warning(f"Skip stream error: {e}")
            return await mystic.edit_text(_["call_6"])
        button = stream_markup(_, chat_id)
        img = await _safe_gen_thumb(videoid)
        try:
            await mystic.delete()
        except Exception:
            pass
        cap = _["stream_1"].format(
            f"https://t.me/{app.username}?start=info_{videoid}",
            title[:23],
            check[0]["dur"],
            user,
        )
        try:
            run = await message.reply_photo(
                photo=img,
                caption=cap,
                reply_markup=InlineKeyboardMarkup(button),
            )
        except Exception:
            run = await message.reply_photo(
                photo=config.STREAM_IMG_URL,
                caption=cap,
                reply_markup=InlineKeyboardMarkup(button),
            )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "stream"
    elif "index_" in queued:
        try:
            await Sarkar.skip_stream(chat_id, videoid, video=status)
        except:
            return await message.reply_text(_["call_6"])
        button = stream_markup(_, chat_id)
        run = await message.reply_photo(
            photo=config.STREAM_IMG_URL,
            caption=_["stream_2"].format(user),
            reply_markup=InlineKeyboardMarkup(button),
        )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "tg"
    else:
        try:
            await Sarkar.skip_stream(chat_id, queued, video=status)
        except:
            return await message.reply_text(_["call_6"])
        if videoid == "telegram":
            button = stream_markup(_, chat_id)
            run = await message.reply_photo(
                photo=config.TELEGRAM_AUDIO_URL
                if str(streamtype) == "audio"
                else config.TELEGRAM_VIDEO_URL,
                caption=_["stream_1"].format(
                    config.SUPPORT_GROUP, title[:23], check[0]["dur"], user
                ),
                reply_markup=InlineKeyboardMarkup(button),
            )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
        elif videoid == "soundcloud":
            button = stream_markup(_, chat_id)
            run = await message.reply_photo(
                photo=config.SOUNCLOUD_IMG_URL
                if str(streamtype) == "audio"
                else config.TELEGRAM_VIDEO_URL,
                caption=_["stream_1"].format(
                    config.SUPPORT_GROUP, title[:23], check[0]["dur"], user
                ),
                reply_markup=InlineKeyboardMarkup(button),
            )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
        else:
            button = stream_markup(_, chat_id)
            img = await _safe_gen_thumb(videoid)
            cap = _["stream_1"].format(
                f"https://t.me/{app.username}?start=info_{videoid}",
                title[:23],
                check[0]["dur"],
                user,
            )
            try:
                run = await message.reply_photo(
                    photo=img,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await message.reply_photo(
                    photo=config.STREAM_IMG_URL,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "stream"
