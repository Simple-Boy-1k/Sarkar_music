# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
#
# 📖 License:
# This source code is open for educational and non-commercial use ONLY.
# You are required to retain this credit in all copies or substantial portions of this file.
# Commercial use, redistribution, or removal of this notice is strictly prohibited
# without prior written permission from the author.
#
# ❤️ Made with dedication and love by Sarkar | Simple-Boy-1k
# -----------------------------------------------

from typing import Union

from pyrogram import filters, types
from pyrogram.types import InlineKeyboardMarkup, Message

from Sarkar_music import app
from Sarkar_music.utils import help_pannel
from Sarkar_music.utils.database import get_lang
from Sarkar_music.utils.decorators.language import LanguageStart, languageCB
from Sarkar_music.utils.inline.help import help_back_markup, private_help_panel
from config import BANNED_USERS, START_IMG_URL, SUPPORT_GROUP
from strings import get_string, helpers


async def _safe_edit(cb: types.CallbackQuery, text: str, reply_markup=None):
    try:
        await cb.edit_message_text(text, reply_markup=reply_markup)
    except Exception:
        try:
            await cb.edit_message_caption(text, reply_markup=reply_markup)
        except Exception:
            pass


@app.on_message(filters.command(["help"]) & filters.private & ~BANNED_USERS)
@app.on_callback_query(filters.regex("settings_back_helper") & ~BANNED_USERS)
async def helper_private(
    client: app, update: Union[types.Message, types.CallbackQuery]
):
    is_callback = isinstance(update, types.CallbackQuery)
    if is_callback:
        try:
            await update.answer()
        except Exception:
            pass
        chat_id = update.message.chat.id
        language = await get_lang(chat_id)
        _ = get_string(language)
        keyboard = help_pannel(_, True)
        await _safe_edit(
            update,
            _["help_1"].format(SUPPORT_GROUP),
            reply_markup=keyboard,
        )
    else:
        try:
            await update.delete()
        except Exception:
            pass
        language = await get_lang(update.chat.id)
        _ = get_string(language)
        keyboard = help_pannel(_)
        await update.reply_photo(
            photo=START_IMG_URL,
            caption=_["help_1"].format(SUPPORT_GROUP),
            reply_markup=keyboard,
        )


@app.on_message(filters.command(["help"]) & filters.group & ~BANNED_USERS)
@LanguageStart
async def help_com_group(client, message: Message, _):
    keyboard = private_help_panel(_)
    await message.reply_text(
        _["help_2"],
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


@app.on_callback_query(filters.regex("help_callback") & ~BANNED_USERS)
@languageCB
async def helper_cb(client, CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    cb = CallbackQuery.data.strip().split(None, 1)[1]
    keyboard = help_back_markup(_)
    if cb == "hb16":
        text = helpers.HELP_16.format(app.name)
    else:
        text = getattr(helpers, f"HELP_{cb[2:]}", None)
        if not text:
            return
    await _safe_edit(CallbackQuery, text, reply_markup=keyboard)
