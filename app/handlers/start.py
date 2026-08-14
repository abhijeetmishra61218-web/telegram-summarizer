import logging

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import REQUIRED_CHANNEL_USERNAME, REQUIRED_CHANNEL_LINK, BOT_USERNAME
from app.db.session import async_session
from app.db.models import User, utcnow

logger = logging.getLogger(__name__)

router = Router(name="start")


async def _is_channel_member(bot, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=f"@{REQUIRED_CHANNEL_USERNAME}", user_id=user_id)
    except Exception as e:
        logger.warning("Channel membership check failed for user %s: %s", user_id, e)
        return False
    return member.status not in ("left", "kicked")


async def _record_start(user_id: int) -> None:
    async with async_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            session.add(User(user_id=user_id, started_at=utcnow()))
        elif user.started_at is None:
            user.started_at = utcnow()
        await session.commit()


@router.message(Command("start"), F.chat.type == "private")
async def start_cmd(message: Message):
    if not message.from_user:
        return
    user_id = message.from_user.id

    if not await _is_channel_member(message.bot, user_id):
        kb = InlineKeyboardBuilder()
        kb.button(text="📢 Join Channel", url=REQUIRED_CHANNEL_LINK)
        await message.answer(
            f"To use this bot, please join @{REQUIRED_CHANNEL_USERNAME} first.\n\n"
            "After joining, send /start again to continue.",
            reply_markup=kb.as_markup(),
        )
        return

    await _record_start(user_id)

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Add me to your chat", url=f"https://t.me/{BOT_USERNAME}?startgroup=true")
    await message.answer(
        "Hey there! 👋 I'm CatchUp AI — your AI-powered Telegram group assistant.\n\n"
        "Add me to your group and let me summarize chats, generate voice summaries, "
        "set your language & voice, discover personalities with /vibe, and more!\n\n"
        "Use /help to see what I can do.\n\n"
        f"📢 Updates: @{REQUIRED_CHANNEL_USERNAME}",
        reply_markup=kb.as_markup(),
    )
