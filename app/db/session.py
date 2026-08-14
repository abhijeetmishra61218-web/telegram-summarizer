from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.config import DATABASE_URL
from app.db.models import Base

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db():
    """Create tables if they don't exist. Fine for dev; use real migrations (alembic) later."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Lightweight migration for existing DBs created before the
        # audio_summary_count column existed on chats.
        result = await conn.execute(text("PRAGMA table_info(chats)"))
        columns = {row[1] for row in result.fetchall()}
        if "audio_summary_count" not in columns:
            await conn.execute(
                text("ALTER TABLE chats ADD COLUMN audio_summary_count INTEGER NOT NULL DEFAULT 0")
            )
