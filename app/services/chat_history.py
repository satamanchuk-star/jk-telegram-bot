"""Сервис истории диалогов с персистентным хранением и структурированным сжатием."""
from __future__ import annotations

import json
import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatHistory

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20
COMPRESS_THRESHOLD = 30  # сжимать, если записей больше

# ---------------------------------------------------------------------------
# Промпты сжатия
# ---------------------------------------------------------------------------
STRUCTURED_SUMMARY_PROMPT = (
    "Проанализируй диалог и верни JSON:\n"
    "{\n"
    '  "resolved": ["тема1: краткое решение", "тема2: что выяснили"],\n'
    '  "pending": ["вопрос, на который не ответили"],\n'
    '  "user_style": "краткое описание стиля общения пользователя",\n'
    '  "key_facts": ["важный факт из диалога"]\n'
    "}\n"
    "Максимум 3 элемента в каждом массиве. Только факты из диалога."
)

PLAIN_SUMMARY_PROMPT = (
    "Сожми диалог в 3–5 предложений. Только главные темы и выводы. "
    "Начни со слов: «В этом разговоре жилец...»"
)


async def save_message(
    session: AsyncSession,
    *,
    chat_id: int,
    user_id: int | None,
    role: str,
    message: str,
    topic_id: int | None = None,
) -> ChatHistory:
    """Сохраняет сообщение в историю."""
    entry = ChatHistory(
        chat_id=chat_id,
        user_id=user_id,
        role=role,
        message=message,
        topic_id=topic_id,
    )
    session.add(entry)
    return entry


async def load_context(
    session: AsyncSession,
    chat_id: int,
    user_id: int | None,
    *,
    limit: int = HISTORY_LIMIT,
) -> list[str]:
    """Загружает историю диалога как список строк для контекста AI.

    Учитывает structured_summary — разворачивает JSON в читаемые подсказки.
    """
    stmt = (
        select(ChatHistory)
        .where(ChatHistory.chat_id == chat_id, ChatHistory.user_id == user_id)
        .order_by(ChatHistory.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = list(reversed(result.scalars().all()))

    lines: list[str] = []
    for r in rows:
        if r.role == "structured_summary" and r.message:
            try:
                data = json.loads(r.message)
                resolved = data.get("resolved", [])
                pending = data.get("pending", [])
                key_facts = data.get("key_facts", [])
                if resolved:
                    lines.append(f"summary: Уже обсудили: {'; '.join(resolved)}")
                if pending:
                    lines.append(f"summary: Нерешённый вопрос: {'; '.join(pending)}")
                if key_facts:
                    lines.append(f"summary: Ключевые факты: {'; '.join(key_facts)}")
            except (json.JSONDecodeError, AttributeError):
                lines.append(f"summary: {r.message[:200]}")
        else:
            lines.append(f"{r.role}: {r.message[:300]}")
    return lines


async def _try_compress_history(
    session: AsyncSession,
    chat_id: int,
    user_id: int | None,
) -> bool:
    """Сжимает историю при превышении порога. Возвращает True если сжал."""
    stmt = (
        select(ChatHistory)
        .where(
            ChatHistory.chat_id == chat_id,
            ChatHistory.user_id == user_id,
            ChatHistory.role != "structured_summary",
        )
        .order_by(ChatHistory.created_at.asc())
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()

    if len(rows) < COMPRESS_THRESHOLD:
        return False

    # Берём первые 20 записей для сжатия
    to_compress = rows[:20]
    dialog_text = "\n".join(f"{r.role}: {r.message[:200]}" for r in to_compress)

    # Пробуем структурированное сжатие через AI
    from app.config import settings

    summary_json: str | None = None
    if settings.enable_structured_summary:
        try:
            from app.services.ai_module import get_ai_client

            ai = get_ai_client()
            raw = await ai.summarize(
                f"{STRUCTURED_SUMMARY_PROMPT}\n\nДиалог:\n{dialog_text}",
                chat_id=chat_id,
            )
            # Проверяем, что получили валидный JSON
            json.loads(raw)
            summary_json = raw
        except Exception as exc:
            logger.warning("Структурированное сжатие не удалось: %s", exc)

    # Fallback — простой текст
    if summary_json is None:
        try:
            from app.services.ai_module import get_ai_client

            ai = get_ai_client()
            summary_text = await ai.summarize(
                f"{PLAIN_SUMMARY_PROMPT}\n\nДиалог:\n{dialog_text}",
                chat_id=chat_id,
            )
            summary_json = None  # сохраним как plain
        except Exception:
            summary_text = f"Сжатая история за {datetime.utcnow().date()}"
            summary_json = None

    # Удаляем сжатые записи
    for r in to_compress:
        await session.delete(r)

    # Сохраняем summary
    role = "structured_summary" if summary_json else "summary"
    content = summary_json if summary_json else summary_text  # type: ignore[possibly-undefined]
    session.add(
        ChatHistory(
            chat_id=chat_id,
            user_id=user_id,
            role=role,
            message=content,
        )
    )
    logger.info("HISTORY: сжата история chat_id=%s user_id=%s", chat_id, user_id)
    return True


async def maybe_compress(
    session: AsyncSession,
    chat_id: int,
    user_id: int | None,
) -> None:
    """Проверяет и при необходимости сжимает историю."""
    await _try_compress_history(session, chat_id, user_id)
