from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, func, desc

from app.db.session import async_session
from app.db.models import Message as MessageModel, User, Nickname, Chat
from app.config import MAX_CUSTOM_MESSAGE_COUNT
from app.keyboards.summary_kb import (
    language_kb, confirm_default_language_kb,
    message_count_kb, summary_type_kb, output_format_kb, voice_gender_kb,
    default_choice_kb
)
from app.handlers.summary_states import SummaryFlow, DefaultFlow
from app.services.summarizer import SummaryRequest, generate_summary
from app.services.tts import generate_audio
from app.utils.autodelete import schedule_delete
import os

router = Router(name="summary")


async def _next_audio_summary_number(chat_id: int) -> int:
    """
    Returns the next sequential number to use for this chat's audio
    summary filename (0, 1, 2, ...), persisted per-chat in the DB so it
    survives bot restarts.
    """
    async with async_session() as session:
        chat = await session.get(Chat, chat_id)
        if chat is None:
            chat = Chat(chat_id=chat_id, audio_summary_count=0)
            session.add(chat)
        number = chat.audio_summary_count
        chat.audio_summary_count += 1
        await session.commit()
        return number


async def _get_default_language(user_id: int) -> str | None:
    async with async_session() as session:
        user = await session.get(User, user_id)
        return user.default_language if user else None


async def _save_default_language(user_id: int, language: str):
    async with async_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id, default_language=language)
            session.add(user)
        else:
            user.default_language = language
        await session.commit()


async def _get_default_voice(user_id: int) -> str | None:
    async with async_session() as session:
        user = await session.get(User, user_id)
        return user.default_voice if user else None


async def _save_default_voice(user_id: int, voice: str):
    async with async_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id, default_voice=voice)
            session.add(user)
        else:
            user.default_voice = voice
        await session.commit()


async def _advance(callback: CallbackQuery, text: str, reply_markup=None):
    try:
        await callback.message.delete()
    except Exception:
        pass
    sent = await callback.bot.send_message(
        callback.message.chat.id, text, reply_markup=reply_markup
    )
    schedule_delete(sent)
    return sent


@router.message(Command("summary"))
async def start_summary(message: Message, state: FSMContext):
    schedule_delete(message)

    await state.clear()
    await state.update_data(
        chat_id=message.chat.id,
        chat_title=message.chat.title or "this group",
        requested_by=message.from_user.id,
    )

    saved_language = await _get_default_language(message.from_user.id)
    if saved_language:
        await state.update_data(language=saved_language)
        await state.set_state(SummaryFlow.choosing_count)
        reply = await message.reply("How many recent messages should I analyze?", reply_markup=message_count_kb())
    else:
        await state.set_state(SummaryFlow.choosing_language)
        reply = await message.reply("🌐 Select your language:", reply_markup=language_kb())
    schedule_delete(reply)


@router.callback_query(SummaryFlow.choosing_language, F.data.startswith("lang:"))
async def choose_language(callback: CallbackQuery, state: FSMContext):
    language = callback.data.split(":", 1)[1]
    await state.update_data(language=language)
    await state.set_state(SummaryFlow.confirming_default_language)
    await _advance(callback, "Would you like to make this your default language?", confirm_default_language_kb())
    await callback.answer()


@router.callback_query(SummaryFlow.confirming_default_language, F.data.startswith("langdefault:"))
async def confirm_default_language(callback: CallbackQuery, state: FSMContext):
    choice = callback.data.split(":", 1)[1]
    data = await state.get_data()
    if choice == "yes":
        await _save_default_language(callback.from_user.id, data["language"])
    await state.set_state(SummaryFlow.choosing_count)
    await _advance(callback, "How many recent messages should I analyze?", message_count_kb())
    await callback.answer()


@router.callback_query(SummaryFlow.choosing_count, F.data.startswith("count:"))
async def choose_count(callback: CallbackQuery, state: FSMContext):
    value = callback.data.split(":", 1)[1]

    if value == "custom":
        await state.set_state(SummaryFlow.awaiting_custom_count)
        await _advance(callback, f"Send me a number (up to {MAX_CUSTOM_MESSAGE_COUNT:,}).")
        await callback.answer()
        return

    await state.update_data(requested_count=int(value))
    await state.set_state(SummaryFlow.choosing_type)
    await _advance(callback, "What type of summary?", summary_type_kb())
    await callback.answer()


@router.message(SummaryFlow.awaiting_custom_count)
async def custom_count_entered(message: Message, state: FSMContext):
    schedule_delete(message)

    if not message.text or not message.text.strip().isdigit():
        reply = await message.reply("Please send a plain number.")
        schedule_delete(reply)
        return

    n = int(message.text.strip())
    if n <= 0 or n > MAX_CUSTOM_MESSAGE_COUNT:
        reply = await message.reply(f"Please choose a number between 1 and {MAX_CUSTOM_MESSAGE_COUNT:,}.")
        schedule_delete(reply)
        return

    await state.update_data(requested_count=n)
    await state.set_state(SummaryFlow.choosing_type)
    reply = await message.reply("What type of summary?", reply_markup=summary_type_kb())
    schedule_delete(reply)


@router.callback_query(SummaryFlow.choosing_type, F.data.startswith("type:"))
async def choose_type(callback: CallbackQuery, state: FSMContext):
    summary_type = callback.data.split(":", 1)[1]
    await state.update_data(summary_type=summary_type)
    await state.set_state(SummaryFlow.choosing_format)
    await _advance(callback, "What output?", output_format_kb())
    await callback.answer()


@router.callback_query(SummaryFlow.choosing_format, F.data.startswith("format:"))
async def choose_format(callback: CallbackQuery, state: FSMContext):
    output_format = callback.data.split(":", 1)[1]
    await state.update_data(output_format=output_format)

    if output_format in ("audio", "both"):
        saved_voice = await _get_default_voice(callback.from_user.id)
        if saved_voice:
            await state.update_data(voice=saved_voice)
            await callback.answer()
            await _run_summary(callback, state)
            return

        await state.set_state(SummaryFlow.choosing_voice)
        await _advance(callback, "Choose voice", voice_gender_kb())
        await callback.answer()
        return

    await callback.answer()
    await _run_summary(callback, state)


@router.callback_query(SummaryFlow.choosing_voice, F.data.startswith("voice:"))
async def choose_voice(callback: CallbackQuery, state: FSMContext):
    voice = callback.data.split(":", 1)[1]
    await state.update_data(voice=voice)
    await callback.answer()
    await _run_summary(callback, state)


@router.message(Command("default"))
async def start_default(message: Message, state: FSMContext):
    schedule_delete(message)
    await state.clear()
    await state.set_state(DefaultFlow.choosing_option)
    reply = await message.reply("Which default do you want to change?", reply_markup=default_choice_kb())
    schedule_delete(reply)


@router.callback_query(DefaultFlow.choosing_option, F.data.startswith("defaultchoice:"))
async def choose_default_option(callback: CallbackQuery, state: FSMContext):
    option = callback.data.split(":", 1)[1]

    if option == "language":
        await state.set_state(DefaultFlow.choosing_language)
        await _advance(callback, "🌐 Select your new default language:", language_kb())
    else:
        await state.set_state(DefaultFlow.choosing_voice)
        await _advance(callback, "Select your new default voice:", voice_gender_kb())

    await callback.answer()


@router.callback_query(DefaultFlow.choosing_language, F.data.startswith("lang:"))
async def set_default_language(callback: CallbackQuery, state: FSMContext):
    language = callback.data.split(":", 1)[1]
    await _save_default_language(callback.from_user.id, language)
    try:
        await callback.message.delete()
    except Exception:
        pass
    done = await callback.bot.send_message(
        callback.message.chat.id, f"Done — your default language is now set to {language.capitalize()}."
    )
    schedule_delete(done)
    await callback.answer()
    await state.clear()


@router.callback_query(DefaultFlow.choosing_voice, F.data.startswith("voice:"))
async def set_default_voice(callback: CallbackQuery, state: FSMContext):
    voice = callback.data.split(":", 1)[1]
    await _save_default_voice(callback.from_user.id, voice)
    try:
        await callback.message.delete()
    except Exception:
        pass
    done = await callback.bot.send_message(
        callback.message.chat.id, f"Done — your default voice is now set to {voice.capitalize()}."
    )
    schedule_delete(done)
    await callback.answer()
    await state.clear()


async def _fetch_recent_messages(chat_id: int, requested_count: int):
    async with async_session() as session:
        total = await session.scalar(
            select(func.count()).select_from(MessageModel).where(MessageModel.chat_id == chat_id)
        )
        result = await session.execute(
            select(MessageModel)
            .where(MessageModel.chat_id == chat_id)
            .order_by(desc(MessageModel.sent_at))
            .limit(requested_count)
        )
        rows = list(reversed(result.scalars().all()))
        return rows, total or 0


async def _fetch_nicknames(chat_id: int, requester_id: int) -> dict[str, str]:
    async with async_session() as session:
        result = await session.execute(
            select(Nickname).where(
                Nickname.chat_id == chat_id,
                Nickname.set_by_user_id == requester_id,
            )
        )
        return {n.username: n.nickname for n in result.scalars().all()}


async def _run_summary(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    chat_id = data["chat_id"]
    chat_title = data["chat_title"]
    requested_count = data["requested_count"]
    summary_type = data["summary_type"]
    language = data.get("language", "english")
    output_format = data.get("output_format", "text")
    requester_id = data.get("requested_by", callback.from_user.id)

    try:
        await callback.message.delete()
    except Exception:
        pass

    rows, total_available = await _fetch_recent_messages(chat_id, requested_count)

    nickname_map = await _fetch_nicknames(chat_id, requester_id)

    messages_payload = [
        {
            "sender": (
                nickname_map.get((r.sender_username or "").lower())
                or r.sender_display_name
                or r.sender_username
                or "Unknown"
            ),
            "text": r.text or r.caption or "",
            "sent_at": r.sent_at,
        }
        for r in rows
    ]

    summary_text = await generate_summary(
        SummaryRequest(
            chat_title=chat_title,
            messages=messages_payload,
            summary_type=summary_type,
            language=language,
        )
    )

    if output_format in ("text", "both"):
        await callback.bot.send_message(callback.message.chat.id, summary_text)

    if output_format in ("audio", "both"):
        voice_gender = data.get("voice", "female")
        audio_path = await generate_audio(summary_text, language, voice_gender)
        try:
            summary_number = await _next_audio_summary_number(callback.message.chat.id)
            display_name = f"summary{summary_number}.mp3"
            await callback.bot.send_audio(
                callback.message.chat.id,
                FSInputFile(audio_path, filename=display_name),
                title="Summary",
            )
        finally:
            os.remove(audio_path)

    await state.clear()
