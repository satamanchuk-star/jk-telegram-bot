import logging
from aiogram import Router, Bot, F
from aiogram.types import Message
from aiogram.enums import ChatMemberStatus

from services.ai import AIService
from services.moderation import ModerationService
from services.rag import RAGService

logger = logging.getLogger(__name__)
router = Router()

CHAT_SYSTEM_PROMPT = """Ты — дружелюбный и полезный бот в русскоязычном Telegram-чате.

Твоя главная задача — отвечать на вопросы пользователей, используя контекст из базы знаний чата.

ПРАВИЛА:
1. Отвечай на русском языке.
2. Будь дружелюбным и естественным, общайся как обычный участник чата.
3. Если в базе знаний есть релевантная информация — используй её для ответа.
4. Если информации нет — честно скажи, что не знаешь, но попробуй помочь общими знаниями.
5. Отвечай кратко и по делу, не пиши длинные тексты без необходимости.
6. Можешь использовать лёгкий юмор, если уместно.
7. Не нужно каждый раз упоминать, что ты бот — просто отвечай на вопрос.

{rag_context}"""


async def _should_respond(message: Message, bot: Bot) -> bool:
    """Determine if the bot should respond to this message."""
    bot_info = await bot.get_me()

    # Direct reply to bot's message
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.id == bot_info.id:
            return True

    # Bot mentioned by username
    if bot_info.username and message.text:
        if f"@{bot_info.username}" in message.text:
            return True

    return False


async def _handle_moderation(
    message: Message, bot: Bot, moderation: ModerationService
) -> bool:
    """Run moderation check. Returns True if message was handled (deleted/banned)."""
    if not message.text:
        return False

    result = await moderation.check_message(message.text)
    action = result["action"]
    reason = result.get("reason", "")

    if action == "ok":
        return False

    if action == "warn":
        logger.info(
            "Moderation WARN chat=%s user=%s reason=%s",
            message.chat.id,
            message.from_user.id if message.from_user else "?",
            reason,
        )
        return False

    if action == "delete":
        try:
            await message.delete()
            logger.info(
                "Moderation DELETE chat=%s msg=%s reason=%s",
                message.chat.id,
                message.message_id,
                reason,
            )
        except Exception as e:
            logger.error("Failed to delete message: %s", e)
        return True

    if action == "ban":
        try:
            await message.delete()
            if message.from_user:
                await bot.ban_chat_member(message.chat.id, message.from_user.id)
                logger.info(
                    "Moderation BAN chat=%s user=%s reason=%s",
                    message.chat.id,
                    message.from_user.id,
                    reason,
                )
        except Exception as e:
            logger.error("Failed to ban user: %s", e)
        return True

    return False


@router.message(F.text)
async def handle_text_message(
    message: Message,
    bot: Bot,
    ai: AIService,
    moderation: ModerationService,
    rag: RAGService,
    moderation_enabled: bool,
):
    if not message.text or not message.from_user:
        return

    # Skip commands
    if message.text.startswith("/"):
        return

    # Run moderation (if enabled)
    if moderation_enabled and message.chat.type != "private":
        was_moderated = await _handle_moderation(message, bot, moderation)
        if was_moderated:
            return

    # Check if we should respond
    if not await _should_respond(message, bot):
        return

    # Build context from RAG database
    query = message.text
    bot_info = await bot.get_me()
    if bot_info.username:
        query = query.replace(f"@{bot_info.username}", "").strip()

    relevant_context = await rag.get_context(message.chat.id, query)
    general_context = await rag.get_general_context(message.chat.id)

    # Combine contexts
    context_parts = []
    if relevant_context:
        context_parts.append(
            f"Релевантные сообщения из базы знаний чата:\n{relevant_context}"
        )
    if general_context and general_context != relevant_context:
        context_parts.append(
            f"Общий контекст из базы знаний чата:\n{general_context}"
        )

    if context_parts:
        rag_section = "КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ:\n" + "\n\n".join(context_parts)
    else:
        rag_section = "База знаний пуста. Отвечай на основе своих общих знаний."

    system = CHAT_SYSTEM_PROMPT.format(rag_context=rag_section)

    # Generate response
    response = await ai.chat(system, query)
    if response:
        await message.reply(response)
