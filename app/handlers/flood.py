"""Why: apply anti-flood rules to keep discussions readable."""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta

from aiogram import Bot, Router
from aiogram.types import ChatPermissions, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.flood import FLOOD_WINDOW_SECONDS, get_escalated_mute, is_flooding, record_flood
from app.services.telegram import is_admin

router = Router()

USER_WINDOWS: dict[int, deque[datetime]] = defaultdict(deque)


def _display_user(message: Message) -> str:
    """Return user display string for logs."""
    username = message.from_user.username or ""
    tag = f"@{username}" if username else message.from_user.full_name
    return f"{tag} ({message.from_user.id})"


async def _log_admin(bot: Bot, text: str) -> None:
    """Send moderation log to admin chat."""
    await bot.send_message(settings.admin_log_chat_id, text)


@router.message()
async def handle_flood(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Detect and punish flooding in forum chat."""
    if message.chat.id != settings.forum_chat_id:
        return
    if await is_admin(bot, message.chat.id, message.from_user.id):
        return

    now = datetime.utcnow()
    window = USER_WINDOWS[message.from_user.id]
    window.append(now)
    while window and (now - window[0]).total_seconds() > FLOOD_WINDOW_SECONDS:
        window.popleft()

    if not is_flooding(list(window)):
        return

    mute_minutes = await get_escalated_mute(session, message.from_user.id)
    await bot.restrict_chat_member(
        settings.forum_chat_id,
        message.from_user.id,
        until_date=now + timedelta(minutes=mute_minutes),
        permissions=ChatPermissions(can_send_messages=False),
    )
    await record_flood(session, message.from_user.id, mute_minutes)
    await message.answer(
        f"{message.from_user.mention_html()} остынь, пожалуйста. "
        "Слишком часто пишешь.",
        parse_mode="HTML",
    )
    await _log_admin(
        bot,
        f"#антифлуд\nПользователь: {_display_user(message)}\nСрок: {mute_minutes}m",
    )
    window.clear()
