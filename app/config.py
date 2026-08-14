import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./summarizer.db")
MAX_CUSTOM_MESSAGE_COUNT = int(os.getenv("MAX_CUSTOM_MESSAGE_COUNT", "10000"))

MESSAGE_COUNT_PRESETS = [100, 500, 1000, 5000]

ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}

REQUIRED_CHANNEL_USERNAME = os.getenv("REQUIRED_CHANNEL_USERNAME", "CatchUpSummary")
REQUIRED_CHANNEL_LINK = os.getenv("REQUIRED_CHANNEL_LINK", f"https://t.me/{REQUIRED_CHANNEL_USERNAME}")

BOT_USERNAME = os.getenv("BOT_USERNAME", "CatchUpSummaryBot")

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN is not set. Copy .env.example to .env and fill in your token."
    )
