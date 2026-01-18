"""Why: centralize scheduled jobs for digest and weekly ratings."""
from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger


def build_scheduler() -> AsyncIOScheduler:
    """Create and return scheduler instance."""
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    return scheduler


def daily_digest_trigger() -> CronTrigger:
    """Cron for daily digest at 21:00."""
    return CronTrigger(hour=21, minute=0)


def weekly_rating_trigger() -> CronTrigger:
    """Cron for weekly rating on Saturday 21:00."""
    return CronTrigger(day_of_week="sat", hour=21, minute=0)
