import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv

from config import Config
from database import Database
from services.ai import AIService
from services.moderation import ModerationService
from services.rag import RAGService
from handlers import commands, messages

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


async def main():
    load_dotenv()
    config = Config.from_env()

    # Database
    db = Database(config.db_path)
    await db.connect()

    # Services
    ai = AIService(config.openai_api_key, config.openai_base_url, config.openai_model)
    moderation = ModerationService(ai)
    rag = RAGService(db, config.rag_max_context_messages)

    # Bot
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=None),
    )
    dp = Dispatcher()

    # Register routers (commands first, then general message handler)
    dp.include_router(commands.router)
    dp.include_router(messages.router)

    # Inject dependencies via middleware-like approach using dispatcher data
    dp["db"] = db
    dp["ai"] = ai
    dp["moderation"] = moderation
    dp["rag"] = rag
    dp["moderation_enabled"] = config.moderation_enabled

    logger.info("Bot starting...")

    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
