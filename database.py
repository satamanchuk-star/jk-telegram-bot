import aiosqlite
import datetime


class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def connect(self):
        self._db = await aiosqlite.connect(self.db_path)
        self._db.row_factory = aiosqlite.Row
        await self._create_tables()

    async def close(self):
        if self._db:
            await self._db.close()

    async def _create_tables(self):
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS rag_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                user_id INTEGER,
                username TEXT,
                text TEXT NOT NULL,
                added_by_id INTEGER NOT NULL,
                added_by_username TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(chat_id, message_id)
            )
        """)
        await self._db.execute("""
            CREATE INDEX IF NOT EXISTS idx_rag_chat ON rag_messages(chat_id)
        """)
        await self._db.commit()

    async def add_rag_message(
        self,
        chat_id: int,
        message_id: int,
        user_id: int | None,
        username: str | None,
        text: str,
        added_by_id: int,
        added_by_username: str | None,
    ) -> bool:
        """Save a message to the RAG database. Returns True if added, False if duplicate."""
        try:
            await self._db.execute(
                """
                INSERT INTO rag_messages
                    (chat_id, message_id, user_id, username, text, added_by_id, added_by_username, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_id,
                    message_id,
                    user_id,
                    username,
                    text,
                    added_by_id,
                    added_by_username,
                    datetime.datetime.now(datetime.timezone.utc).isoformat(),
                ),
            )
            await self._db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def get_rag_context(self, chat_id: int, query: str, limit: int = 15) -> list[dict]:
        """Retrieve relevant RAG messages for a chat.

        Uses simple keyword matching — searches for words from the query in stored messages.
        Messages are ranked by how many query words they contain.
        """
        words = [w.lower() for w in query.split() if len(w) > 2]
        if not words:
            cursor = await self._db.execute(
                "SELECT text, username, created_at FROM rag_messages WHERE chat_id = ? ORDER BY created_at DESC LIMIT ?",
                (chat_id, limit),
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

        # Build a query that scores messages by number of matching words
        conditions = " + ".join(
            [f"(CASE WHEN LOWER(text) LIKE ? THEN 1 ELSE 0 END)" for _ in words]
        )
        params = [f"%{w}%" for w in words]

        sql = f"""
            SELECT text, username, created_at, ({conditions}) as relevance
            FROM rag_messages
            WHERE chat_id = ? AND ({conditions}) > 0
            ORDER BY relevance DESC, created_at DESC
            LIMIT ?
        """
        all_params = params + params + [chat_id] + params + [limit]

        cursor = await self._db.execute(sql, all_params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_all_rag_messages(self, chat_id: int, limit: int = 50) -> list[dict]:
        """Get all RAG messages for a chat (for general context)."""
        cursor = await self._db.execute(
            "SELECT text, username, created_at FROM rag_messages WHERE chat_id = ? ORDER BY created_at DESC LIMIT ?",
            (chat_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def count_rag_messages(self, chat_id: int) -> int:
        cursor = await self._db.execute(
            "SELECT COUNT(*) FROM rag_messages WHERE chat_id = ?", (chat_id,)
        )
        row = await cursor.fetchone()
        return row[0]

    async def delete_rag_message(self, chat_id: int, message_id: int) -> bool:
        cursor = await self._db.execute(
            "DELETE FROM rag_messages WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )
        await self._db.commit()
        return cursor.rowcount > 0
