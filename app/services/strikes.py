"""Why: handle strike lifecycle rules for profanity violations."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.models import Strike


STRIKE_WINDOW_DAYS = 30


async def add_strike(session: AsyncSession, user_id: int) -> int:
    """Add a strike and return new strike count."""
    now = datetime.utcnow()
    strike = await session.get(Strike, user_id)
    if strike is None:
        strike = Strike(user_id=user_id, first_strike_at=now, strike_count=1)
        session.add(strike)
        await session.commit()
        return strike.strike_count

    if now - strike.first_strike_at > timedelta(days=STRIKE_WINDOW_DAYS):
        strike.first_strike_at = now
        strike.strike_count = 1
    else:
        strike.strike_count += 1
    await session.commit()
    return strike.strike_count
