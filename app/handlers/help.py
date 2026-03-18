"""Хэндлер упоминаний бота: отвечает на вопросы жителей.

Цепочка: KB → RAG → FAQ → AI → Fallback
Автокоррекция: если пользователь поправляет бота — сохраняем факт в RAG.
"""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import Message

from app.database import get_session
from app.services.ai_module import get_ai_client

logger = logging.getLogger(__name__)

router = Router(name="help")


async def _get_bot_reply_text(message: Message) -> str | None:
    """Возвращает текст сообщения бота, на которое отвечает пользователь."""
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.is_bot:
            return message.reply_to_message.text or message.reply_to_message.caption
    return None


async def mention_help(message: Message) -> None:
    """Основной хэндлер: обрабатывает упоминание бота или реплай на бота."""
    if not message.text and not message.caption:
        return

    text = (message.text or message.caption or "").strip()
    if not text:
        return

    chat_id = message.chat.id
    user_id = message.from_user.id if message.from_user else None
    topic_id = message.message_thread_id

    # Проверяем, реплай ли это на сообщение бота
    bot_reply_text = await _get_bot_reply_text(message)
    is_reply_to_bot = bot_reply_text is not None

    # --- Автокоррекция: пользователь поправляет бота ---
    if is_reply_to_bot and bot_reply_text:
        from app.config import settings
        from app.services.learning import is_likely_correction, detect_and_apply_correction

        if settings.enable_learning and is_likely_correction(text, bot_reply_text):
            try:
                async for session in get_session():
                    applied = await detect_and_apply_correction(
                        session,
                        chat_id=chat_id,
                        user_id=user_id or 0,
                        user_text=text,
                        bot_reply=bot_reply_text,
                    )
                    if applied:
                        await message.reply(
                            "Спасибо за поправку! Записал, в следующий раз не ошибусь 📝"
                        )
                        return
            except Exception:
                logger.warning("Не удалось обработать коррекцию.", exc_info=True)

    # --- Основной ответ ---
    ai_client = get_ai_client()

    try:
        async for session in get_session():
            answer, source = await ai_client.assistant_reply(
                text,
                chat_id=chat_id,
                user_id=user_id,
                topic_id=topic_id,
                db_session=session,
            )

            # Сохраняем в историю
            try:
                from app.services.chat_history import save_message, maybe_compress

                await save_message(
                    session,
                    chat_id=chat_id,
                    user_id=user_id,
                    role="user",
                    message=text[:500],
                    topic_id=topic_id,
                )
                await save_message(
                    session,
                    chat_id=chat_id,
                    user_id=user_id,
                    role="assistant",
                    message=answer[:500],
                    topic_id=topic_id,
                )
                await session.commit()
                await maybe_compress(session, chat_id, user_id)
            except Exception:
                logger.warning("Не удалось сохранить историю", exc_info=True)

            # Записываем в FAQ
            try:
                from app.services.faq import record_question

                await record_question(session, chat_id, text, answer, answer_source=source)
                await session.commit()
            except Exception:
                logger.debug("FAQ record failed", exc_info=True)

            await message.reply(answer)
            return

    except Exception:
        logger.error("Ошибка в mention_help", exc_info=True)
        await message.reply(
            "Не удалось получить ответ. Попробуй позже или позвони в УК: +7 (495) 401-60-06"
        )
