from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select

from app.db.session import async_session
from app.db.models import Nickname
from app.utils.autodelete import schedule_delete

router = Router(name="nickname")


@router.message(Command("nickname"))
async def set_nickname(message: Message):
    schedule_delete(message)

    if not message.from_user:
        return

    parts = message.text.split(maxsplit=2)

    if len(parts) < 3 or not parts[1].startswith("@"):
        reply = await message.reply("Usage: /nickname @username Nickname")
        schedule_delete(reply)
        return

    username = parts[1][1:].lower().strip()
    nickname = parts[2].strip()
    setter_id = message.from_user.id

    if not username or not nickname:
        reply = await message.reply("Usage: /nickname @username Nickname")
        schedule_delete(reply)
        return

    async with async_session() as session:
        result = await session.execute(
            select(Nickname).where(
                Nickname.chat_id == message.chat.id,
                Nickname.username == username,
                Nickname.set_by_user_id == setter_id,
            )
        )
        row = result.scalar_one_or_none()
        if row:
            row.nickname = nickname
        else:
            row = Nickname(
                chat_id=message.chat.id,
                username=username,
                nickname=nickname,
                set_by_user_id=setter_id,
            )
            session.add(row)
        await session.commit()

    reply = await message.reply(
        f'Got it — I\'ll call @{username} "{nickname}" whenever *you* get a summary or vibe check in this group.'
    )
    schedule_delete(reply)
