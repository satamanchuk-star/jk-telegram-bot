"""Why: define database schema for persistence of moderation and game data."""
from __future__ import annotations

from datetime import datetime, date

from sqlalchemy import Date, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for declarative models."""


class User(Base):
    """Known forum user cache."""

    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_admin_cache: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Strike(Base):
    """Strike tracking for profanity."""

    __tablename__ = "strikes"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_strike_at: Mapped[datetime] = mapped_column(DateTime)
    strike_count: Mapped[int] = mapped_column(Integer, default=0)


class Flood(Base):
    """Flood escalation tracking."""

    __tablename__ = "flood"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_flood_at: Mapped[datetime] = mapped_column(DateTime)
    last_mute_minutes: Mapped[int] = mapped_column(Integer, default=0)


class NeighborsProfile(Base):
    """Profiles for neighbors topic introductions."""

    __tablename__ = "neighbors_profiles"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    building: Mapped[str] = mapped_column(String(128))
    apt: Mapped[str | None] = mapped_column(String(64), nullable=True)
    about: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GameStats(Base):
    """Statistics for game 21."""

    __tablename__ = "games_stats"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coins: Mapped[int] = mapped_column(Integer, default=100)
    games_played: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AdminCoinGrant(Base):
    """Daily admin coin grants."""

    __tablename__ = "admin_coin_grants"
    __table_args__ = (UniqueConstraint("user_id", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer)
    date: Mapped[date] = mapped_column(Date)
    granted_sum: Mapped[int] = mapped_column(Integer, default=0)
