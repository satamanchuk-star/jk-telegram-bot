"""Why: centralize configuration loading for predictable runtime behavior."""
from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the bot."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str = Field(alias="BOT_TOKEN")
    forum_chat_id: int = Field(alias="FORUM_CHAT_ID")
    admin_log_chat_id: int = Field(alias="ADMIN_LOG_CHAT_ID")

    topic_rules: int = Field(alias="TOPIC_RULES")
    topic_important: int = Field(alias="TOPIC_IMPORTANT")
    topic_buildings_41_42: int = Field(alias="TOPIC_BUILDINGS_41_42")
    topic_building_2: int = Field(alias="TOPIC_BUILDING_2")
    topic_building_3: int = Field(alias="TOPIC_BUILDING_3")
    topic_complaints: int = Field(alias="TOPIC_COMPLAINTS")
    topic_rides: int = Field(alias="TOPIC_RIDES")
    topic_smoke: int = Field(alias="TOPIC_SMOKE")
    topic_pets: int = Field(alias="TOPIC_PETS")
    topic_repair: int = Field(alias="TOPIC_REPAIR")
    topic_realty: int = Field(alias="TOPIC_REALTY")
    topic_parents: int = Field(alias="TOPIC_PARENTS")
    topic_ads: int = Field(alias="TOPIC_ADS")
    topic_games: int = Field(alias="TOPIC_GAMES")
    topic_gate: int = Field(alias="TOPIC_GATE")
    topic_services: int = Field(alias="TOPIC_SERVICES")
    topic_uk: int = Field(alias="TOPIC_UK")
    topic_neighbors: int = Field(alias="TOPIC_NEIGHBORS")
    topic_market: int = Field(alias="TOPIC_MARKET")
    topic_duplex: int = Field(alias="TOPIC_DUPLEX")

    data_dir: Path = Path("data")
    db_path: Path = Path("data/bot.db")
    badwords_path: Path = Path("data/badwords.txt")


settings = Settings()
