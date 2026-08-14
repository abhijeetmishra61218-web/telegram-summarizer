import os
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.fsm.context import FSMContext
from sqlalchemy import select

from app.db.session import async_session
from app.db.models import Message as MessageModel, Nickname, User
from app.keyboards.summary_kb import language_kb, output_format_kb, voice_gender_kb
from app.handlers.summary_states import VibeFlow
from app.services.summarizer import VibeRequest, generate_vibe
from app.services.tts import generate_audio
from app.utils.autodelete import schedule_delete

router = Router(name="vibe")

MAX_VIBE_MESSAGES = 500


async def _resolve_person_name(chat_id: int, username: str, requester_id: int) -> str | None:
    async with async_session() as session:
        nick = await session.execute(
            select(Nickname).where(
                Nickname.chat_id == chat_id,
                Nickname.username == username,
                Nickname.set_by_user_id == requester_id,
            )
        )
        nick_row = nick.scalar_one_or_none()
        if nick_row:
            return nick_row.nickname

        result = await session.execute(
            select(MessageModel.sender_display_name)
            .where(MessageModel.chat_id == chat_id, MessageModel.sender_username == username)
            .limit(1)
        )
        row = result.first()
        return row[0] if row and row[0] else None


async def _fetch_person_messages(chat_id: int, username: str) -> list[str]:
    async with async_session() as session:
        result = await session.execute(
            select(MessageModel.text, MessageModel.caption)
            .where(MessageModel.chat_id == chat_id, MessageModel.sender_username == username)
            .order_by(MessageModel.sent_at.desc())
            .limit(MAX_VIBE_MESSAGES)
        )
        rows = list(reversed(result.all()))
        return [(t or c or "") for t, c in rows]


async def _get_default_language(user_id: int) -> str | None:
    async with async_session() as session:
        user = await session.get(User, user_id)
        return user.default_language if user else None


async def _get_default_voice(user_id: int) -> str | None:
    async with async_session() as session:
        user = await session.get(User, user_id)
        return user.default_voice if user else None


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


@router.message(Command("vibe"))
async def start_vibe(message: Message, state: FSMContext):
    schedule_delete(message)

    parts = message.text.split()
    if len(parts) < 2 or not parts[1].startswith("@"):
        reply = await message.reply("Usage: /vibe @username")
        schedule_delete(reply)
        return

    username = parts[1][1:].lower().strip()
    chat_id = message.chat.id
    requester_id = message.from_user.id

    person_messages = await _fetch_person_messages(chat_id, username)
    if not person_messages:
        reply = await message.reply(f"I don't have any messages from @{username} yet in this group.")
        schedule_delete(reply)
        return

    person_name = await _resolve_person_name(chat_id, username, requester_id) or username

    await state.clear()
    await state.update_data(
        chat_id=chat_id,
        chat_title=message.chat.title or "this group",
        target_username=username,
        person_name=person_name,
    )

    saved_language = await _get_default_language(requester_id)
    if saved_language:
        await state.update_data(language=saved_language)
        await state.set_state(VibeFlow.choosing_format)
        reply = await message.reply("What output?", reply_markup=output_format_kb())
    else:
        await state.set_state(VibeFlow.choosing_language)
        reply = await message.reply("🌐 Select your language:", reply_markup=language_kb())
    schedule_delete(reply)


@router.callback_query(VibeFlow.choosing_language, F.data.startswith("lang:"))
async def vibe_choose_language(callback: CallbackQuery, state: FSMContext):
    language = callback.data.split(":", 1)[1]
    await state.update_data(language=language)
    await state.set_state(VibeFlow.choosing_format)
    await _advance(callback, "What output?", output_format_kb())
    await callback.answer()


@router.callback_query(VibeFlow.choosing_format, F.data.startswith("format:"))
async def vibe_choose_format(callback: CallbackQuery, state: FSMContext):
    output_format = callback.data.split(":", 1)[1]
    await state.update_data(output_format=output_format)

    if output_format in ("audio", "both"):
        saved_voice = await _get_default_voice(callback.from_user.id)
        if saved_voice:
            await state.update_data(voice=saved_voice)
            await callback.answer()
            await _run_vibe(callback, state)
            return

        await state.set_state(VibeFlow.choosing_voice)
        await _advance(callback, "Choose voice", voice_gender_kb())
        await callback.answer()
        return

    await callback.answer()
    await _run_vibe(callback, state)


@router.callback_query(VibeFlow.choosing_voice, F.data.startswith("voice:"))
async def vibe_choose_voice(callback: CallbackQuery, state: FSMContext):
    voice = callback.data.split(":", 1)[1]
    await state.update_data(voice=voice)
    await callback.answer()
    await _run_vibe(callback, state)


async def _run_vibe(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    chat_id = data["chat_id"]
    chat_title = data["chat_title"]
    target_username = data["target_username"]
    person_name = data["person_name"]
    language = data.get("language", "english")
    output_format = data.get("output_format", "text")

    try:
        await callback.message.delete()
    except Exception:
        pass

    person_messages = await _fetch_person_messages(chat_id, target_username)

    vibe_text = await generate_vibe(
        VibeRequest(
            person_name=person_name,
            chat_title=chat_title,
            messages=person_messages,
            language=language,
        )
    )

    if output_format in ("text", "both"):
        await callback.bot.send_message(callback.message.chat.id, vibe_text)

    if output_format in ("audio", "both"):
        voice_gender = data.get("voice", "female")
        audio_path = await generate_audio(vibe_text, language, voice_gender)
        try:
            await callback.bot.send_audio(
                callback.message.chat.id, FSInputFile(audio_path), title=f"Vibe check: {person_name}"
            )
        finally:
            os.remove(audio_path)

    await state.clear()
