"""RAG-сервис: хранение и поиск сообщений для контекстных ответов."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RagMessage

logger = logging.getLogger(__name__)

_RAG_DEFAULT_TTL_DAYS = 90
_RAG_CORRECTION_TTL_DAYS = 180


async def add_rag_message(
    session: AsyncSession,
    *,
    chat_id: int,
    message_text: str,
    added_by_user_id: int | None = None,
    source_user_id: int | None = None,
    source: str = "community",
    ttl_days: int = _RAG_DEFAULT_TTL_DAYS,
) -> RagMessage:
    """Добавляет сообщение в RAG-базу с TTL."""
    expires_at = datetime.utcnow() + timedelta(days=ttl_days)
    msg = RagMessage(
        chat_id=chat_id,
        message_text=message_text,
        added_by_user_id=added_by_user_id,
        source_user_id=source_user_id,
        source=source,
        ttl_days=ttl_days,
        expires_at=expires_at,
    )
    session.add(msg)
    logger.debug("RAG: добавлено сообщение chat_id=%s source=%s", chat_id, source)
    return msg


async def search_rag(
    session: AsyncSession,
    *,
    chat_id: int,
    query: str,
    limit: int = 5,
) -> list[str]:
    """Простой поиск по RAG: возвращает актуальные сообщения для chat_id."""
    now = datetime.utcnow()
    stmt = (
        select(RagMessage)
        .where(
            RagMessage.chat_id == chat_id,
            RagMessage.expires_at > now,
        )
        .order_by(RagMessage.created_at.desc())
        .limit(limit * 3)
    )
    result = await session.execute(stmt)
    messages = result.scalars().all()

    # Простая релевантность: сколько слов из query встречается в тексте
    query_words = set(query.lower().split())
    scored = []
    for msg in messages:
        text_lower = msg.message_text.lower()
        overlap = sum(1 for w in query_words if w in text_lower)
        scored.append((msg.message_text, overlap))

    scored.sort(key=lambda x: x[1], reverse=True)
    return [text for text, _ in scored[:limit]]


async def cleanup_expired_rag(session: AsyncSession) -> int:
    """Удаляет истёкшие RAG-записи. Возвращает количество удалённых."""
    from sqlalchemy import delete

    now = datetime.utcnow()
    result = await session.execute(
        delete(RagMessage).where(RagMessage.expires_at <= now)
    )
    deleted = result.rowcount
    if deleted:
        await session.commit()
        logger.info("RAG cleanup: удалено %d устаревших записей", deleted)
    return deleted
