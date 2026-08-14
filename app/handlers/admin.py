"""
Admin-only commands. Every handler checks the caller's Telegram user id
against app.config.ADMIN_IDS and silently no-ops for anyone else.
"""

import re
import logging

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from sqlalchemy import select, func

from app.config import ADMIN_IDS
from app.db.session import async_session
from app.db.models import User, Chat

logger = logging.getLogger(__name__)

router = Router(name="admin")

_PUBLIC_POST_LINK_RE = re.compile(r"(?:https?://)?t\.me/([A-Za-z0-9_]{5,32})/(\d+)")


def _is_admin(message: Message) -> bool:
    return bool(message.from_user) and message.from_user.id in ADMIN_IDS


@router.message(Command("users"))
async def users_cmd(message: Message):
    if not _is_admin(message):
        return
    async with async_session() as session:
        total = await session.scalar(
            select(func.count()).select_from(User).where(User.started_at.is_not(None))
        )
    await message.reply(f"👥 Total users who started the bot: {total or 0}")


@router.message(Command("groups"))
async def groups_cmd(message: Message):
    if not _is_admin(message):
        return
    async with async_session() as session:
        result = await session.execute(
            select(Chat).where(Chat.left_at.is_(None)).order_by(Chat.bot_joined_at)
        )
        chats = result.scalars().all()

    if not chats:
        await message.reply("Not currently in any groups.")
        return

    lines = [f"📋 Groups ({len(chats)} total):"]
    for c in chats[:100]:
        lines.append(f"• {c.title or 'Untitled group'} ({c.chat_id})")
    if len(chats) > 100:
        lines.append(f"...and {len(chats) - 100} more.")

    await message.reply("\n".join(lines))


async def _broadcast(bot, text: str, target_ids: list[int]) -> tuple[int, int]:
    link_match = _PUBLIC_POST_LINK_RE.search(text)

    sent = failed = 0
    for target_id in target_ids:
        try:
            if link_match:
                channel_username, post_id = link_match.group(1), int(link_match.group(2))
                await bot.copy_message(
                    chat_id=target_id,
                    from_chat_id=f"@{channel_username}",
                    message_id=post_id,
                )
            else:
                await bot.send_message(target_id, text)
            sent += 1
        except Exception as e:
            failed += 1
            logger.info("Broadcast to %s failed: %s", target_id, e)
    return sent, failed


@router.message(Command("adbot"))
async def adbot_cmd(message: Message, command: CommandObject):
    if not _is_admin(message):
        return

    text = (command.args or "").strip()
    if not text:
        await message.reply("Usage: /adbot <message text or public post link>")
        return

    async with async_session() as session:
        result = await session.execute(select(User.user_id).where(User.started_at.is_not(None)))
        target_ids = [row[0] for row in result.all()]

    sent, failed = await _broadcast(message.bot, text, target_ids)
    await message.reply(f"📤 Sent to {sent} user(s). Failed: {failed}.")


@router.message(Command("adgroup"))
async def adgroup_cmd(message: Message, command: CommandObject):
    if not _is_admin(message):
        return

    text = (command.args or "").strip()
    if not text:
        await message.reply("Usage: /adgroup <message text or public post link>")
        return

    async with async_session() as session:
        result = await session.execute(select(Chat.chat_id).where(Chat.left_at.is_(None)))
        target_ids = [row[0] for row in result.all()]

    sent, failed = await _broadcast(message.bot, text, target_ids)
    await message.reply(f"📤 Sent to {sent} group(s). Failed: {failed}.")
