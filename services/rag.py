import logging
from database import Database

logger = logging.getLogger(__name__)


class RAGService:
    def __init__(self, db: Database, max_context_messages: int = 15):
        self.db = db
        self.max_context = max_context_messages

    async def get_context(self, chat_id: int, query: str) -> str:
        """Build context string from RAG database for a given query."""
        relevant = await self.db.get_rag_context(chat_id, query, self.max_context)
        if not relevant:
            return ""

        lines = []
        for msg in relevant:
            author = msg.get("username") or "Аноним"
            lines.append(f"[{author}]: {msg['text']}")

        return "\n".join(lines)

    async def get_general_context(self, chat_id: int) -> str:
        """Get general context from all saved messages (most recent)."""
        messages = await self.db.get_all_rag_messages(chat_id, self.max_context)
        if not messages:
            return ""

        lines = []
        for msg in messages:
            author = msg.get("username") or "Аноним"
            lines.append(f"[{author}]: {msg['text']}")

        return "\n".join(lines)
