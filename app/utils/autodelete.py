"""
Auto-delete helper for ephemeral bot messages.

Product rule: every message that's part of a flow — language/count/type/
format/voice prompts, confirmations, usage errors, "Done" replies, and the
user's own command messages that trigger those flows — gets deleted after
AUTO_DELETE_SECONDS. The two exceptions are the FINAL result messages of
/summary and /vibe: the summary text and the generated audio. Those are
never scheduled for deletion. Callers must not call schedule_delete() on
those two.
"""

import asyncio
import contextlib
import logging

from aiogram.types import Message

logger = logging.getLogger(__name__)

AUTO_DELETE_SECONDS = 30

# Keep strong references to in-flight delete tasks so they aren't garbage
# collected before they run (asyncio only holds a weak ref otherwise).
_pending_deletes: set[asyncio.Task] = set()


def schedule_delete(message: Message | None, delay: int = AUTO_DELETE_SECONDS) -> None:
    """Fire-and-forget: delete `message` after `delay` seconds.

    Safe to call with None so call sites don't need to guard every call
    site. Deletion failures (already gone, bot lacks delete rights, private
    chat, etc.) are swallowed — this is best-effort cleanup, not a critical
    path, and should never raise into the handler that called it.
    """
    if message is None:
        return
    task = asyncio.create_task(_delete_later(message, delay))
    _pending_deletes.add(task)
    task.add_done_callback(_pending_deletes.discard)


async def _delete_later(message: Message, delay: int) -> None:
    await asyncio.sleep(delay)
    with contextlib.suppress(Exception):
        await message.delete()
