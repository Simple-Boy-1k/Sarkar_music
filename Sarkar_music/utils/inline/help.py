# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import inspect
import random
from typing import Union

from pyrogram.enums import ButtonStyle
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from Sarkar_music import app

COLOR_STYLES = [
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
    ButtonStyle.DEFAULT,
]

_SUPPORTS_ICON = (
    "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton.__init__).parameters
)


def auto_color():
    return random.choice(COLOR_STYLES)


def _btn(text, emoji_id=None, **kwargs):
    if _SUPPORTS_ICON and emoji_id:
        kwargs["icon_custom_emoji_id"] = str(emoji_id)
    return InlineKeyboardButton(text=text, **kwargs)


def help_pannel(_, START: Union[bool, int] = None):
    first = [
        _btn(
            text=_["CLOSE_BUTTON"],
            emoji_id="5122933683820430249",
            callback_data="close",
            style=ButtonStyle.DANGER,
        )
    ]
    second = [
        _btn(
            text=_["BACK_BUTTON"],
            emoji_id="4904862405902730286",
            callback_data="settingsback_helper",
            style=auto_color(),
        ),
    ]
    mark = second if START else first
    upl = InlineKeyboardMarkup(
        [
            [
                _btn(
                    text=_["H_B_1"],
                    emoji_id="5116116063188157350",
                    callback_data="help_callback hb1",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_2"],
                    emoji_id="5084979757905347540",
                    callback_data="help_callback hb2",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_3"],
                    emoji_id="5116380246626534280",
                    callback_data="help_callback hb3",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_4"],
                    emoji_id="5116151848855667552",
                    callback_data="help_callback hb4",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_5"],
                    emoji_id="5125286720308249351",
                    callback_data="help_callback hb5",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_6"],
                    emoji_id="5118744200921219799",
                    callback_data="help_callback hb6",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_7"],
                    emoji_id="5116309444090661129",
                    callback_data="help_callback hb7",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_8"],
                    emoji_id="5134438483867206614",
                    callback_data="help_callback hb8",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_9"],
                    emoji_id="4904936030232117798",
                    callback_data="help_callback hb9",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_10"],
                    emoji_id="5121007227779416740",
                    callback_data="help_callback hb10",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_11"],
                    emoji_id="5172447776205702031",
                    callback_data="help_callback hb11",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_12"],
                    emoji_id="5084613633418199991",
                    callback_data="help_callback hb12",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_13"],
                    emoji_id="5085022089103016925",
                    callback_data="help_callback hb13",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_14"],
                    emoji_id="5222472119295684375",
                    callback_data="help_callback hb14",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_15"],
                    emoji_id="5116414868357907335",
                    callback_data="help_callback hb15",
                    style=auto_color(),
                ),
            ],
            mark,
        ]
    )
    return upl


def help_back_markup(_):
    upl = InlineKeyboardMarkup(
        [
            [
                _btn(
                    text=_["BACK_BUTTON"],
                    emoji_id="4904862405902730286",
                    callback_data="settings_back_helper",
                    style=auto_color(),
                ),
            ]
        ]
    )
    return upl


def private_help_panel(_):
    buttons = [
        [
            _btn(
                text=_["S_B_4"],
                emoji_id="5172834782823842584",
                url=f"https://t.me/{app.username}?start=help",
                style=auto_color(),
            ),
        ],
    ]
    return buttons
