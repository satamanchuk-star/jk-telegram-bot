import os
from dataclasses import dataclass, field


@dataclass
class Config:
    # Telegram
    bot_token: str = ""
    # OpenAI-compatible API
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    # Database
    db_path: str = "rag_messages.db"
    # RAG settings
    rag_max_context_messages: int = 15
    # Moderation
    moderation_enabled: bool = True

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            bot_token=os.environ["BOT_TOKEN"],
            openai_api_key=os.environ["OPENAI_API_KEY"],
            openai_base_url=os.environ.get("OPENAI_BASE_URL", cls.openai_base_url),
            openai_model=os.environ.get("OPENAI_MODEL", cls.openai_model),
            db_path=os.environ.get("DB_PATH", cls.db_path),
            rag_max_context_messages=int(
                os.environ.get("RAG_MAX_CONTEXT_MESSAGES", cls.rag_max_context_messages)
            ),
            moderation_enabled=os.environ.get("MODERATION_ENABLED", "true").lower()
            == "true",
        )
