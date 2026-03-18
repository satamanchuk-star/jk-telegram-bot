"""Конфигурация бота ЖК «Живописный»."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Bot ---
    bot_token: str = "PLACEHOLDER_BOT_TOKEN"
    bot_username: str = "jk_zhivopisny_bot"

    # --- DB ---
    db_url: str = "sqlite+aiosqlite:///./data/bot.db"

    # --- OpenRouter AI ---
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "anthropic/claude-3-haiku"

    # --- Topics (Telegram thread/topic IDs) ---
    topic_gate: int | None = None       # Шлагбаум
    topic_repair: int | None = None     # Ремонт
    topic_complaints: int | None = None # Жалобы
    topic_pets: int | None = None       # Питомцы
    topic_parents: int | None = None    # Мамы и папы
    topic_realty: int | None = None     # Недвижимость
    topic_rides: int | None = None      # Попутчики
    topic_services: int | None = None   # Услуги
    topic_uk: int | None = None         # УК
    topic_smoke: int | None = None      # Курилка
    topic_market: int | None = None     # Барахолка
    topic_neighbors: int | None = None  # Соседи

    # --- Feature flags ---
    enable_learning: bool = True         # Автокоррекция
    enable_topic_context: bool = True    # Topic-aware контекст
    enable_structured_summary: bool = True  # Структурированное сжатие истории
    enable_moderation_calibration: bool = True  # Калибровка модерации

    # --- Limits ---
    history_limit: int = 20
    rag_limit: int = 5
    kb_min_score: float = 0.15


settings = Settings()
