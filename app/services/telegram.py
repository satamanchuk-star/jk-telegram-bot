"""Why: wrap Telegram admin checks for reuse across handlers."""
from __future__ import annotations

from aiogram import Bot


async def is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Return True if user has admin privileges in chat."""
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status in {"administrator", "creator"}
