"""Why: entry point wires bot, storage, handlers, and scheduler together."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from dotenv import load_dotenv

from app.config import settings
from app.handlers import admin, digest, flood, gate, games21, help, moderation, neighbors, users
from app.logging_setup import setup_logging
from app.middlewares.db import DbSessionMiddleware
from app.services.scheduler import build_scheduler, daily_digest_trigger, weekly_rating_trigger
from app.storage.db import get_sessionmaker, init_db


async def _run_daily_digest(bot: Bot) -> None:
    """Wrapper to post daily digest."""
    await digest.post_daily_digest(bot)


async def _run_weekly_rating(bot: Bot) -> None:
    """Wrapper to post weekly rating."""
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        await games21.post_weekly_rating(bot, session)


async def main() -> None:
    """Main entry point."""
    load_dotenv()
    setup_logging()
    logging.info("Starting bot")

    await init_db()

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())

    dp.include_router(users.router)
    dp.include_router(help.router)
    dp.include_router(moderation.router)
    dp.include_router(flood.router)
    dp.include_router(gate.router)
    dp.include_router(neighbors.router)
    dp.include_router(games21.router)
    dp.include_router(admin.router)
    dp.include_router(digest.router)

    scheduler = build_scheduler()
    scheduler.add_job(_run_daily_digest, daily_digest_trigger(), args=[bot])
    scheduler.add_job(_run_weekly_rating, weekly_rating_trigger(), args=[bot])
    scheduler.start()

    try:
        await dp.start_polling(bot)
    except TelegramAPIError as exc:
        logging.exception("Telegram API error: %s", exc)
        await bot.send_message(settings.admin_log_chat_id, f"#ошибка\n{exc}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
