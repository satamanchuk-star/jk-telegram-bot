"""Why: provide user-facing help and onboarding commands."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from app.config import settings

router = Router()


HELP_TEXT = (
    "Привет! Я бот форума ЖК. Помогаю с порядком, играми и полезными анкетами.\n\n"
    "Основное:\n"
    "• Мат и ссылки запрещены (кроме Telegram).\n"
    "• Анкеты: шлагбаум и знакомство с соседями.\n"
    "• Игра: /21 в теме игр.\n\n"
    "Правила: см. тему правил."
)


def _is_bot_mentioned(message: Message) -> bool:
    """Check if the bot is mentioned in a message."""
    if not message.text:
        return False
    bot_username = message.bot.username if message.bot else None
    if not bot_username:
        return False
    return f"@{bot_username.lower()}" in message.text.lower()


@router.message(CommandStart())
@router.message(Command("help"))
async def handle_help(message: Message) -> None:
    """Send short help message."""
    await message.reply(f"{HELP_TEXT}\n\nТема правил: {settings.topic_rules}")


@router.message()
async def handle_mention_help(message: Message) -> None:
    """Reply with help on bot mention."""
    if not _is_bot_mentioned(message):
        return
    await message.reply(f"{HELP_TEXT}\n\nТема правил: {settings.topic_rules}")
