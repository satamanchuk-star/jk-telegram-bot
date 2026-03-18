"""Точка входа бота ЖК «Живописный»."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

from app.config import settings
from app.database import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def on_startup(bot: Bot) -> None:
    await init_db()
    me = await bot.get_me()
    logger.info("Бот запущен: @%s", me.username)


def _mentions_bot(message: Message, bot_username: str) -> bool:
    """Проверяет, упомянут ли бот в сообщении."""
    text = message.text or message.caption or ""
    return f"@{bot_username}" in text


async def main() -> None:
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()

    # Регистрация хэндлеров
    from app.handlers.help import router as help_router, mention_help

    dp.include_router(help_router)

    # Обработка команды /start
    @dp.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        await message.reply(
            "Привет! Я помощник жителей ЖК «Живописный».\n\n"
            "Задай вопрос о жизни в комплексе — отвечу по базе знаний.\n"
            "Контакты УК: +7 (495) 401-60-06\n"
            "Аварийка: +7 (495) 085-33-30"
        )

    # Обработка упоминаний бота и реплаев на его сообщения
    bot_username = settings.bot_username

    @dp.message()
    async def handle_all_messages(message: Message) -> None:
        # Реплай на сообщение бота
        if (
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.is_bot
        ):
            await mention_help(message)
            return

        # Упоминание бота
        if _mentions_bot(message, bot_username):
            # Убираем упоминание из текста
            text = (message.text or message.caption or "").replace(
                f"@{bot_username}", ""
            ).strip()
            if text:
                # Создаём «чистое» сообщение для хэндлера
                # (просто передаём оригинальное — хэндлер сам уберёт упоминание)
                await mention_help(message)

    dp.startup.register(on_startup)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
