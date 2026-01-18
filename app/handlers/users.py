"""Why: keep a lightweight cache of known users for admin commands."""
from __future__ import annotations

from aiogram import Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.storage.models import User

router = Router()


@router.message()
async def handle_user_cache(message: Message, session: AsyncSession) -> None:
    """Upsert user cache for forum participants."""
    if message.chat.id != settings.forum_chat_id:
        return
    user = message.from_user
    existing = await session.get(User, user.id)
    if existing is None:
        session.add(User(user_id=user.id, username=user.username))
    else:
        existing.username = user.username
    await session.commit()
