"""Why: publish daily humorous digest based on message activity."""
from __future__ import annotations

from collections import defaultdict

from aiogram import Bot, Router
from aiogram.types import Message

from app.config import settings
from app.services.topics import TOPIC_LABELS

router = Router()

DAILY_COUNTS: dict[int, int] = defaultdict(int)


@router.message()
async def track_activity(message: Message) -> None:
    """Track per-topic activity for daily digest."""
    if message.chat.id != settings.forum_chat_id:
        return
    if message.message_thread_id is None:
        return
    DAILY_COUNTS[message.message_thread_id] += 1


def build_digest_text() -> str:
    """Compose digest text from current counters."""
    if not DAILY_COUNTS:
        return "Сегодня было удивительно тихо. Все экономили слова и энергию."

    sorted_topics = sorted(DAILY_COUNTS.items(), key=lambda item: item[1], reverse=True)
    top_topics = sorted_topics[:10]
    lines = ["Ежедневная сводка: кратко и по делу."]
    for topic_id, count in top_topics:
        label = TOPIC_LABELS.get(topic_id, f"Тема {topic_id}")
        lines.append(f"• {label}: {count} сообщений")
    lines.append("Берегите соседей и батарейки смартфона.")

    return "\n".join(lines[:15])


async def post_daily_digest(bot: Bot) -> None:
    """Send digest to smoke topic and reset counters."""
    text = build_digest_text()
    await bot.send_message(
        settings.forum_chat_id,
        text,
        message_thread_id=settings.topic_smoke,
    )
    DAILY_COUNTS.clear()
