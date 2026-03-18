"""Сервис обучения на ошибках: детекция автокоррекций от жителей.

Почему: бот обучается на коррекциях от жителей — если бота поправили, он запоминает.
Принцип безопасности: коррекции идут в RAG (не KB), TTL 180 дней, AI валидирует.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Паттерны коррекции: пользователь поправляет бота
# ---------------------------------------------------------------------------
_CORRECTION_PATTERNS = [
    re.compile(r"(?:нет|не)\s*,?\s*(?:это|там|тут|на самом деле|правильно)", re.I),
    re.compile(r"(?:не\s+так|неправильно|ошибка|ошибаешься|ты\s+не\s+прав)", re.I),
    re.compile(r"(?:а\s+на\s+самом\s+деле|на\s+самом\s+деле|вообще-то)", re.I),
    re.compile(r"(?:уже\s+не\s+работает|уже\s+закрыл|уже\s+переехал)", re.I),
    re.compile(r"(?:номер\s+(?:сменил|изменил|теперь)|адрес\s+(?:другой|изменился))", re.I),
    # "Нет, X, а не Y" — явная коррекция с конструкцией «а не»
    re.compile(r",\s*а\s+не\s+", re.I),
    # "Нет, [существительное]" — отрицание и немедленная поправка
    re.compile(r"(?:нет|не верно)\s*,\s+[а-яёА-ЯЁ]", re.I),
]


@dataclass(slots=True)
class Correction:
    """Исправление, обнаруженное в реплае пользователя на ответ бота."""

    original_reply: str      # Что бот сказал
    correction_text: str     # Что пользователь написал
    extracted_fact: str      # Извлечённый правильный факт
    confidence: float


def is_likely_correction(user_text: str, bot_reply: str) -> bool:  # noqa: ARG001
    """Быстрая проверка: похоже ли сообщение на коррекцию бота."""
    if len(user_text) < 10:
        return False
    return any(p.search(user_text) for p in _CORRECTION_PATTERNS)


async def detect_and_apply_correction(
    session: AsyncSession,
    *,
    chat_id: int,
    user_id: int,
    user_text: str,
    bot_reply: str,
) -> bool:
    """Определяет коррекцию и сохраняет в RAG. Возвращает True если коррекция применена."""
    if not is_likely_correction(user_text, bot_reply):
        return False

    from app.services.ai_module import get_ai_client
    from app.services.rag import add_rag_message

    ai_client = get_ai_client()
    try:
        prompt = (
            f"Бот ответил: {bot_reply[:300]}\n"
            f"Пользователь поправил: {user_text[:300]}\n"
            "Извлеки правильную информацию. Если это действительно коррекция — "
            'верни JSON: {"is_correction": true, "fact": "правильная информация"}\n'
            'Если это не коррекция — верни: {"is_correction": false}'
        )
        raw = await ai_client.extract_user_facts(prompt, chat_id=chat_id)
        data = json.loads(raw)
        if not data.get("is_correction"):
            return False
        fact = str(data.get("fact", ""))
        if not fact or len(fact) < 5:
            return False
    except Exception:
        logger.warning("Не удалось извлечь коррекцию через AI, пропуск.")
        return False

    # Сохраняем в RAG как community correction
    corrected_text = f"[Коррекция от жителя] {fact}"
    await add_rag_message(
        session,
        chat_id=chat_id,
        message_text=corrected_text,
        added_by_user_id=user_id,
        source_user_id=user_id,
        source="correction",
        ttl_days=180,  # Коррекции живут дольше обычных RAG
    )
    await session.commit()
    logger.info("LEARNING: коррекция применена от user_id=%s: %s", user_id, fact[:100])
    return True
