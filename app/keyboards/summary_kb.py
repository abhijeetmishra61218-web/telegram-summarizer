from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from app.config import MESSAGE_COUNT_PRESETS


def language_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🇺🇸 English", callback_data="lang:english")
    kb.button(text="🇮🇳 Hindi", callback_data="lang:hindi")
    kb.button(text="🇮🇳 Hinglish", callback_data="lang:hinglish")
    kb.button(text="🇩🇪 German", callback_data="lang:german")
    kb.button(text="🇷🇺 Russian", callback_data="lang:russian")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def confirm_default_language_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Yes, make default", callback_data="langdefault:yes")
    kb.button(text="❌ No, just this time", callback_data="langdefault:no")
    kb.adjust(1)
    return kb.as_markup()


def message_count_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for n in MESSAGE_COUNT_PRESETS:
        kb.button(text=f"Last {n:,}", callback_data=f"count:{n}")
    kb.button(text="Custom", callback_data="count:custom")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def summary_type_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Quick", callback_data="type:quick")
    kb.button(text="Message-by-message", callback_data="type:mbm")
    kb.adjust(1)
    return kb.as_markup()


def output_format_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Text", callback_data="format:text")
    kb.button(text="Audio", callback_data="format:audio")
    kb.button(text="Text + Audio", callback_data="format:both")
    kb.adjust(3)
    return kb.as_markup()


def default_choice_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Language", callback_data="defaultchoice:language")
    kb.button(text="Voice", callback_data="defaultchoice:voice")
    kb.adjust(2)
    return kb.as_markup()


def voice_gender_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Male", callback_data="voice:male")
    kb.button(text="Female", callback_data="voice:female")
    kb.adjust(2)
    return kb.as_markup()
