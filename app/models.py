"""ORM-модели бота ЖК «Живописный»."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Профиль жителя
# ---------------------------------------------------------------------------


class ResidentProfile(Base):
    """Почему: хранит факты о жителе, извлечённые из диалогов."""

    __tablename__ = "resident_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    chat_id: Mapped[int] = mapped_column(Integer)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(64))
    flat_number: Mapped[str | None] = mapped_column(String(10))
    building: Mapped[str | None] = mapped_column(String(10))
    car_plate: Mapped[str | None] = mapped_column(String(15))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    history: Mapped[list["ChatHistory"]] = relationship(
        "ChatHistory", back_populates="profile", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# История диалогов
# ---------------------------------------------------------------------------


class ChatHistory(Base):
    """Почему: персистентная история для контекстных ответов бота."""

    __tablename__ = "chat_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("resident_profiles.user_id"))
    role: Mapped[str] = mapped_column(String(30))  # user / assistant / structured_summary
    message: Mapped[str] = mapped_column(Text)
    topic_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    profile: Mapped["ResidentProfile | None"] = relationship(
        "ResidentProfile", back_populates="history"
    )


# ---------------------------------------------------------------------------
# Обратная связь
# ---------------------------------------------------------------------------


class AiFeedback(Base):
    """Почему: хранит оценки ответов бота (👍/👎) для анализа качества."""

    __tablename__ = "ai_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    message_id: Mapped[int] = mapped_column(Integer)
    is_positive: Mapped[bool] = mapped_column(Boolean)
    prompt_snippet: Mapped[str | None] = mapped_column(String(200))
    answer_snippet: Mapped[str | None] = mapped_column(String(200))
    answer_source: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# FAQ
# ---------------------------------------------------------------------------


class FrequentQuestion(Base):
    """Почему: автоматически закрепляет лучшие ответы на часто задаваемые вопросы."""

    __tablename__ = "frequent_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    question_key: Mapped[str] = mapped_column(String(200), index=True)
    best_answer: Mapped[str | None] = mapped_column(Text)
    ask_count: Mapped[int] = mapped_column(Integer, default=1)
    positive_ratings: Mapped[int] = mapped_column(Integer, default=0)
    negative_ratings: Mapped[int] = mapped_column(Integer, default=0)
    answer_source: Mapped[str | None] = mapped_column(String(30))
    first_asked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_asked_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


# ---------------------------------------------------------------------------
# RAG-сообщения
# ---------------------------------------------------------------------------


class RagMessage(Base):
    """Почему: хранит сообщения для Retrieval-Augmented Generation."""

    __tablename__ = "rag_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    message_text: Mapped[str] = mapped_column(Text)
    added_by_user_id: Mapped[int | None] = mapped_column(Integer)
    source_user_id: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str | None] = mapped_column(String(30))  # community / correction / etc.
    ttl_days: Mapped[int] = mapped_column(Integer, default=90)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)


# ---------------------------------------------------------------------------
# Модерация
# ---------------------------------------------------------------------------


class ModerationTraining(Base):
    """Почему: хранит обучающие данные для адаптивной модерации."""

    __tablename__ = "moderation_training"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    message_text: Mapped[str] = mapped_column(Text)
    ai_violation_type: Mapped[str | None] = mapped_column(String(50))
    ai_severity: Mapped[int] = mapped_column(Integer, default=0)
    vote_yes: Mapped[int] = mapped_column(Integer, default=0)   # Верное решение
    vote_no: Mapped[int] = mapped_column(Integer, default=0)    # Ложное срабатывание
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ModerationCalibration(Base):
    """Почему: хранит историю автокалибровки модерации на основе feedback."""

    __tablename__ = "moderation_calibrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    violation_type: Mapped[str] = mapped_column(String(50))
    original_severity: Mapped[int] = mapped_column(Integer)
    adjusted_severity: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# Снимок настроения чата
# ---------------------------------------------------------------------------


class MoodSnapshot(Base):
    """Почему: отслеживает эмоциональный фон чата для контекстной модерации."""

    __tablename__ = "mood_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    score: Mapped[int] = mapped_column(Integer, default=0)  # -100..100
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
