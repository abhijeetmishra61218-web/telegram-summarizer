from aiogram.fsm.state import State, StatesGroup


class SummaryFlow(StatesGroup):
    choosing_language = State()
    confirming_default_language = State()
    choosing_count = State()
    awaiting_custom_count = State()
    choosing_type = State()
    choosing_format = State()
    choosing_voice = State()


class DefaultFlow(StatesGroup):
    choosing_option = State()      # language vs voice
    choosing_language = State()
    choosing_voice = State()


class VibeFlow(StatesGroup):
    choosing_language = State()
    choosing_format = State()
    choosing_voice = State()
