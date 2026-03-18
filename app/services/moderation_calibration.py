"""Адаптивная калибровка модерации на основе feedback от жителей.

Почему: ложные срабатывания модерации снижают доверие к боту.
Решение: анализируем голоса за/против и автоматически корректируем severity.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ModerationCalibration, ModerationTraining

logger = logging.getLogger(__name__)

_FALSE_POSITIVE_THRESHOLD = 0.7   # 70%+ голосов «нет» → ложное срабатывание
_MIN_VOTES_FOR_CALIBRATION = 3


async def recalibrate_moderation(session: AsyncSession) -> int:
    """Анализирует голоса за последние 7 дней и корректирует severity-маппинг.

    Возвращает количество созданных калибровок.
    """
    cutoff = datetime.utcnow() - timedelta(days=7)
    stmt = select(ModerationTraining).where(
        and_(
            ModerationTraining.created_at >= cutoff,
            (ModerationTraining.vote_yes + ModerationTraining.vote_no)
            >= _MIN_VOTES_FOR_CALIBRATION,
        )
    )
    result = await session.execute(stmt)
    samples = result.scalars().all()

    adjustments = 0
    for sample in samples:
        total_votes = sample.vote_yes + sample.vote_no
        if total_votes < _MIN_VOTES_FOR_CALIBRATION:
            continue

        false_positive_ratio = sample.vote_no / total_votes
        if false_positive_ratio >= _FALSE_POSITIVE_THRESHOLD and sample.ai_severity >= 2:
            # Большинство считает, что это ложное срабатывание
            adjusted = max(0, sample.ai_severity - 1)
            calibration = ModerationCalibration(
                violation_type=sample.ai_violation_type or "unknown",
                original_severity=sample.ai_severity,
                adjusted_severity=adjusted,
                reason=f"False positive ratio {false_positive_ratio:.0%} ({total_votes} votes)",
                sample_count=total_votes,
            )
            session.add(calibration)
            adjustments += 1
            logger.info(
                "MOD_CALIBRATION: type=%s severity %d→%d (fp_ratio=%.0f%%)",
                sample.ai_violation_type,
                sample.ai_severity,
                adjusted,
                false_positive_ratio * 100,
            )

    if adjustments:
        await session.commit()
        logger.info("MOD_CALIBRATION: создано %d корректировок", adjustments)

    return adjustments


async def get_severity_override(
    session: AsyncSession,
    violation_type: str,
    original_severity: int,
) -> int:
    """Возвращает скорректированный severity с учётом калибровок."""
    stmt = (
        select(ModerationCalibration)
        .where(
            ModerationCalibration.violation_type == violation_type,
            ModerationCalibration.original_severity == original_severity,
        )
        .order_by(ModerationCalibration.created_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    calibration = result.scalar_one_or_none()
    if calibration is None:
        return original_severity
    return max(0, calibration.adjusted_severity)
