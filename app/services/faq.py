"""FAQ-сервис: автоматическое закрепление лучших ответов."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FrequentQuestion

logger = logging.getLogger(__name__)

MIN_ASK_COUNT = 3
MIN_POSITIVE_RATINGS = 2
_KEY_MAX_LEN = 190


def _normalize_question_key(text: str) -> str:
    """Нормализует текст вопроса в ключ для поиска дублей."""
    key = text.lower().strip()
    key = re.sub(r"[^\w\s]", "", key)
    key = re.sub(r"\s+", " ", key)
    return key[:_KEY_MAX_LEN]


def _is_answer_locked(fq: FrequentQuestion) -> bool:
    """Ответ считается «закреплённым», если хорошо оценён и недавно спрашивался."""
    now = datetime.utcnow()
    # Ответ не может быть «залочен», если не спрашивали > 30 дней
    if fq.last_asked_at and now - fq.last_asked_at > timedelta(days=30):
        return False
    return (
        fq.ask_count >= MIN_ASK_COUNT
        and fq.positive_ratings >= MIN_POSITIVE_RATINGS
        and fq.negative_ratings == 0
        and fq.best_answer is not None
    )


async def get_faq_answer(
    session: AsyncSession,
    chat_id: int,
    question: str,
) -> str | None:
    """Возвращает закреплённый FAQ-ответ если есть, иначе None."""
    key = _normalize_question_key(question)
    stmt = select(FrequentQuestion).where(
        FrequentQuestion.chat_id == chat_id,
        FrequentQuestion.question_key == key,
    )
    result = await session.execute(stmt)
    fq = result.scalar_one_or_none()
    if fq is None or not _is_answer_locked(fq):
        return None
    # Обновляем last_asked_at
    fq.last_asked_at = datetime.utcnow()
    fq.ask_count += 1
    return fq.best_answer


async def record_question(
    session: AsyncSession,
    chat_id: int,
    question: str,
    answer: str,
    answer_source: str = "ai",
) -> FrequentQuestion:
    """Регистрирует вопрос. Создаёт или обновляет запись в FAQ."""
    key = _normalize_question_key(question)
    stmt = select(FrequentQuestion).where(
        FrequentQuestion.chat_id == chat_id,
        FrequentQuestion.question_key == key,
    )
    result = await session.execute(stmt)
    fq = result.scalar_one_or_none()

    if fq is None:
        fq = FrequentQuestion(
            chat_id=chat_id,
            question_key=key,
            best_answer=answer,
            ask_count=1,
            positive_ratings=0,
            negative_ratings=0,
            answer_source=answer_source,
            last_asked_at=datetime.utcnow(),
        )
        session.add(fq)
    else:
        fq.ask_count += 1
        fq.last_asked_at = datetime.utcnow()
        # Обновляем ответ если ещё не закреплён
        if not _is_answer_locked(fq):
            fq.best_answer = answer
            fq.answer_source = answer_source

    return fq


async def apply_feedback(
    session: AsyncSession,
    chat_id: int,
    question: str,
    is_positive: bool,
) -> None:
    """Записывает оценку (👍/👎) к вопросу."""
    key = _normalize_question_key(question)
    stmt = select(FrequentQuestion).where(
        FrequentQuestion.chat_id == chat_id,
        FrequentQuestion.question_key == key,
    )
    result = await session.execute(stmt)
    fq = result.scalar_one_or_none()
    if fq is None:
        return
    if is_positive:
        fq.positive_ratings += 1
    else:
        fq.negative_ratings += 1
        # Сброс закрепления при негативной оценке
        if fq.negative_ratings >= 2:
            fq.best_answer = None
            fq.positive_ratings = 0
            fq.negative_ratings = 0
            logger.info("FAQ: сброшен ответ для chat_id=%s key=%r", chat_id, key)
