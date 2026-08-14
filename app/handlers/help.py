from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message

from app.config import REQUIRED_CHANNEL_USERNAME
from app.utils.autodelete import schedule_delete

router = Router(name="help")


@router.message(Command("help"), F.chat.type == "private")
async def help_cmd(message: Message):
    reply = await message.reply(
        "🤖 CatchUp AI — Help\n\n"
        "Here's what I can do:\n"
        "/summary — Get an AI summary of recent chat messages\n"
        "/default — Set or change your default language & voice\n"
        "/vibe — Discover a person's personality from their messages\n"
        "/nickname — Set a nickname for a friend\n\n"
        f"📢 Updates: @{REQUIRED_CHANNEL_USERNAME}\n\n"
        "Just use a command and follow the buttons!"
    )
