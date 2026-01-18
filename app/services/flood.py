"""Why: encapsulate anti-flood timing rules."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.models import Flood


FLOOD_WINDOW_SECONDS = 120
FLOOD_LIMIT = 10
ESCALATION_WINDOW_SECONDS = 3600


def is_flooding(timestamps: list[datetime]) -> bool:
    """Return True if message count exceeds flood limit."""
    return len(timestamps) > FLOOD_LIMIT


async def get_escalated_mute(session: AsyncSession, user_id: int) -> int:
    """Return mute duration based on previous flood events."""
    record = await session.get(Flood, user_id)
    now = datetime.utcnow()
    if record is None:
        return 15
    if now - record.last_flood_at <= timedelta(seconds=ESCALATION_WINDOW_SECONDS):
        return 60
    return 15


async def record_flood(session: AsyncSession, user_id: int, mute_minutes: int) -> None:
    """Persist last flood event for escalation logic."""
    now = datetime.utcnow()
    record = await session.get(Flood, user_id)
    if record is None:
        record = Flood(user_id=user_id, last_flood_at=now, last_mute_minutes=mute_minutes)
        session.add(record)
    else:
        record.last_flood_at = now
        record.last_mute_minutes = mute_minutes
    await session.commit()
