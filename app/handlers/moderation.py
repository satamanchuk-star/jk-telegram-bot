"""Why: enforce forum moderation rules for profanity and links."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Router
from aiogram.types import ChatPermissions, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.links import contains_forbidden_link
from app.services.strikes import add_strike
from app.services.telegram import is_admin

router = Router()


def load_badwords(path: Path) -> list[str]:
    """Load bad words list from file."""
    if not path.exists():
        return []
    return [line.strip().lower() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


BADWORDS = load_badwords(settings.badwords_path)


def _display_user(message: Message) -> str:
    """Return user display string for logs."""
    username = message.from_user.username or ""
    tag = f"@{username}" if username else message.from_user.full_name
    return f"{tag} ({message.from_user.id})"


async def _log_admin(bot: Bot, text: str) -> None:
    """Send moderation log to admin chat."""
    await bot.send_message(settings.admin_log_chat_id, text)


def _shorten_text(text: str, limit: int = 120) -> str:
    """Return shortened preview of text."""
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


@router.message()
async def handle_moderation(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Moderate profanity and links in forum chat."""
    if message.chat.id != settings.forum_chat_id:
        return
    if not message.text:
        return
    if await is_admin(bot, message.chat.id, message.from_user.id):
        return

    text_lower = message.text.lower()
    if any(badword in text_lower for badword in BADWORDS):
        await message.delete()
        strike_count = await add_strike(session, message.from_user.id)
        await message.answer(
            f"@{message.from_user.username or message.from_user.full_name}, "
            "без грубостей. Почитай правила, пожалуйста."
        )
        await _log_admin(
            bot,
            "\n".join(
                [
                    "#мат",
                    f"Пользователь: {_display_user(message)}",
                    f"Страйк: {strike_count}",
                    f"Текст: {_shorten_text(message.text)}",
                ]
            ),
        )
        if strike_count >= 3:
            until_date = datetime.utcnow() + timedelta(hours=24)
            await bot.restrict_chat_member(
                settings.forum_chat_id,
                message.from_user.id,
                until_date=until_date,
                permissions=ChatPermissions(can_send_messages=False),
            )
            await _log_admin(
                bot,
                f"#мут\nПользователь: {_display_user(message)}\nСрок: 24h",
            )
        return

    if contains_forbidden_link(message.text):
        await message.delete()
        await message.answer(
            f"@{message.from_user.username or message.from_user.full_name}, "
            "внешние ссылки запрещены."
        )
        await _log_admin(
            bot,
            "\n".join(
                [
                    "#ссылка",
                    f"Пользователь: {_display_user(message)}",
                    f"Текст: {_shorten_text(message.text)}",
                ]
            ),
        )
