from pyrogram import filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from Sarkar_music import app
import config


@app.on_message(filters.command("repo"))
async def repo_command(_, message: Message):
    caption = (
        "<blockquote><b>❖ SARKAR MUSIC • SOURCE</b></blockquote>\n\n"
        "<blockquote>"
        "<b>👤 DEVELOPER : SARKAR</b>\n"
        "<b>🆔 ID :</b> <code>8056191996</code>\n"
        "<b>⚡ ENGINE : HIGH-QUALITY VC STREAMING</b>\n\n"
        "<b>👇 TAP BELOW TO OPEN REPO OR CONTACT DEVELOPER.</b>"
        "</blockquote>"
    )
    buttons = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text="SOURCE REPO",
                    url="https://github.com/Simple-Boy-1k/Sarkar_music",
                ),
                InlineKeyboardButton(
                    text="DEVELOPER",
                    url="https://t.me/Sarkar_owner1k",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="CLOSE",
                    callback_data="close",
                )
            ],
        ]
    )
    if getattr(config, "START_IMG_URL", None):
        await message.reply_photo(
            photo=config.START_IMG_URL,
            caption=caption,
            reply_markup=buttons,
        )
    else:
        await message.reply_text(
            text=caption,
            reply_markup=buttons,
            disable_web_page_preview=True,
        )
