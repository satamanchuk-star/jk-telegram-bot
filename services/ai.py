import logging
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class AIService:
    def __init__(self, api_key: str, base_url: str, model: str):
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    async def chat(self, system_prompt: str, user_message: str) -> str:
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.7,
                max_tokens=1024,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.error("AI chat error: %s", e)
            return ""

    async def moderate(self, system_prompt: str, message_text: str) -> dict:
        """Returns moderation result: {"action": "ok"|"warn"|"delete"|"ban", "reason": "..."}"""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message_text},
                ],
                temperature=0.1,
                max_tokens=256,
            )
            text = response.choices[0].message.content or ""
            return self._parse_moderation_response(text)
        except Exception as e:
            logger.error("AI moderation error: %s", e)
            return {"action": "ok", "reason": ""}

    @staticmethod
    def _parse_moderation_response(text: str) -> dict:
        text_lower = text.lower().strip()
        # Look for explicit action keywords
        if "action: ban" in text_lower or "ACTION: BAN" in text:
            action = "ban"
        elif "action: delete" in text_lower or "ACTION: DELETE" in text:
            action = "delete"
        elif "action: warn" in text_lower or "ACTION: WARN" in text:
            action = "warn"
        else:
            action = "ok"

        # Extract reason
        reason = ""
        for line in text.split("\n"):
            if line.lower().startswith("reason:"):
                reason = line.split(":", 1)[1].strip()
                break

        return {"action": action, "reason": reason}
