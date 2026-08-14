from datetime import timezone
from aiogram import Router, F
from aiogram.enums import ChatMemberStatus
from aiogram.types import Message, ChatMemberUpdated
from sqlalchemy import select

from app.db.session import async_session
from app.db.models import Chat, Message as MessageModel, utcnow

router = Router(name="ingestion")


async def _ensure_chat(session, chat_id: int, title: str | None) -> Chat:
    chat = await session.get(Chat, chat_id)
    if chat is None:
        chat = Chat(chat_id=chat_id, title=title)
        session.add(chat)
        await session.flush()
    elif chat.left_at is not None:
        chat.left_at = None
    return chat


@router.my_chat_member()
async def on_bot_membership_change(update: ChatMemberUpdated):
    if update.chat.type not in ("group", "supergroup"):
        return

    async with async_session() as session:
        chat = await session.get(Chat, update.chat.id)
        if chat is None:
            chat = Chat(chat_id=update.chat.id, title=update.chat.title)
            session.add(chat)

        new_status = update.new_chat_member.status
        if new_status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED):
            chat.left_at = utcnow()
        else:
            chat.left_at = None
            chat.title = update.chat.title or chat.title

        await session.commit()


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def on_group_message(message: Message):
    async with async_session() as session:
        await _ensure_chat(session, message.chat.id, message.chat.title)

        sender_name = None
        sender_username = None
        sender_id = None
        if message.from_user:
            sender_id = message.from_user.id
            sender_username = message.from_user.username
            sender_name = " ".join(
                filter(None, [message.from_user.first_name, message.from_user.last_name])
            ) or None

        row = MessageModel(
            chat_id=message.chat.id,
            tg_message_id=message.message_id,
            sender_id=sender_id,
            sender_display_name=sender_name,
            sender_username=sender_username,
            text=message.text,
            caption=message.caption,
            reply_to_tg_message_id=(
                message.reply_to_message.message_id if message.reply_to_message else None
            ),
            sent_at=message.date.astimezone(timezone.utc),
        )
        session.add(row)
        await session.commit()


@router.edited_message(F.chat.type.in_({"group", "supergroup"}))
async def on_edited_message(message: Message):
    async with async_session() as session:
        result = await session.execute(
            select(MessageModel).where(
                MessageModel.chat_id == message.chat.id,
                MessageModel.tg_message_id == message.message_id,
            )
        )
        row = result.scalar_one_or_none()
        if row:
            row.text = message.text
            row.caption = message.caption
            row.edited_at = message.edit_date.astimezone(timezone.utc) if message.edit_date else None
            await session.commit()
