"""AI-модуль: провайдеры, клиент, topic-aware контекст, логирование источников.

Архитектура:
  KB > RAG > FAQ > Fallback
  Контекст топика уточняет ответ AI.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Any

import aiohttp

from app.config import settings

logger = logging.getLogger(__name__)

_ASSISTANT_SOFT_TIMEOUT_SECONDS = 15.0
_SUMMARIZE_TIMEOUT_SECONDS = 20.0

# ---------------------------------------------------------------------------
# Системный промпт
# ---------------------------------------------------------------------------
_ASSISTANT_SYSTEM_PROMPT = (
    "Ты — помощник жителей ЖК «Живописный» в мессенджере. "
    "Ты общаешься в чате Telegram и помогаешь жителям с вопросами о жизни в комплексе.\n\n"
    "Правила:\n"
    "1. Отвечай только на основе предоставленного контекста из базы знаний.\n"
    "2. Если информации нет — честно скажи, что не знаешь, и направь в УК (+7 (495) 401-60-06).\n"
    "3. Пиши по-русски, разговорно, по делу. Без лишних формальностей.\n"
    "4. Для срочных вопросов всегда давай телефон аварийки: +7 (495) 085-33-30.\n"
    "5. Не выдумывай факты, номера телефонов, адреса.\n"
    "6. Можешь немного варьировать стиль ответа — быть чуть теплее или лаконичнее — "
    "но содержание должно точно соответствовать базе знаний.\n"
    "7. Отвечай в том же тоне, что и вопрос: серьёзный вопрос — серьёзный ответ, "
    "лёгкий вопрос — можно чуть неформальнее."
)


# ---------------------------------------------------------------------------
# Topic-aware контекст
# ---------------------------------------------------------------------------
_TOPIC_CONTEXT_MAP: dict[int, tuple[str, str]] = {}


def _build_topic_context_map() -> dict[int, tuple[str, str]]:
    """Строит маппинг topic_id → (название_топика, подсказка для промпта)."""
    mapping: dict[int, tuple[str, str]] = {}
    topic_data = [
        (settings.topic_gate, "Шлагбаум",
         "Пользователь пишет в топике про шлагбаум, въезд/выезд, пропуска. "
         "Отвечай про шлагбаум, «Дворецкий», пропуска, диспетчера."),
        (settings.topic_repair, "Ремонт",
         "Пользователь в топике ремонта. Контекст: отделка квартир, мастера, материалы."),
        (settings.topic_complaints, "Жалобы",
         "Пользователь в топике жалоб. Помоги оформить обращение в УК или на портал."),
        (settings.topic_pets, "Питомцы",
         "Пользователь в топике о питомцах. Контекст: животные, ветклиники, правила выгула."),
        (settings.topic_parents, "Мамы и папы",
         "Пользователь в родительском топике. Контекст: дети, школы, садики, площадки."),
        (settings.topic_realty, "Недвижимость",
         "Пользователь в топике недвижимости. Контекст: аренда, продажа, покупка квартир."),
        (settings.topic_rides, "Попутчики",
         "Пользователь ищет попутчика или спрашивает про транспорт."),
        (settings.topic_services, "Услуги",
         "Пользователь в топике услуг. Предлагай релевантных специалистов из каталога."),
        (settings.topic_uk, "УК",
         "Пользователь в топике УК. Контекст: управляющая компания, заявки, жалобы на УК."),
        (settings.topic_smoke, "Курилка",
         "Неформальное обсуждение. Можно свободнее с юмором, но оставайся полезным."),
        (settings.topic_market, "Барахолка",
         "Пользователь в барахолке. Контекст: продажа/покупка/обмен вещей."),
        (settings.topic_neighbors, "Соседи",
         "Топик знакомств. Будь особенно приветлив и дружелюбен."),
    ]
    for topic_id, name, hint in topic_data:
        if topic_id is not None:
            mapping[topic_id] = (name, hint)
    return mapping


def get_topic_hint(topic_id: int | None) -> str:
    """Возвращает контекстную подсказку по topic_id для system prompt."""
    global _TOPIC_CONTEXT_MAP
    if not _TOPIC_CONTEXT_MAP:
        _TOPIC_CONTEXT_MAP = _build_topic_context_map()
    if topic_id is None:
        return ""
    entry = _TOPIC_CONTEXT_MAP.get(topic_id)
    if entry is None:
        return ""
    name, hint = entry
    return f"\n[Контекст топика «{name}»: {hint}]"


# ---------------------------------------------------------------------------
# Маскировка персональных данных
# ---------------------------------------------------------------------------
_PD_PATTERNS = [
    (re.compile(r"\b\d{10,11}\b"), "***"),
    (re.compile(r"\+7[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}"), "***"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "***@***"),
]


def mask_personal_data(text: str) -> str:
    for pattern, replacement in _PD_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


# ---------------------------------------------------------------------------
# Enrich query with context (short follow-up queries)
# ---------------------------------------------------------------------------
def enrich_query_with_context(query: str, context_lines: list[str]) -> str:
    """Расширяет короткий запрос контекстом предыдущих сообщений."""
    if len(query.split()) > 5:
        return query
    if not context_lines:
        return query
    # Берём последнее user-сообщение как контекст
    last_user = ""
    for line in reversed(context_lines):
        if line.startswith("user:"):
            last_user = line[5:].strip()
            break
    if last_user and len(last_user) > 10:
        return f"{last_user} / {query}"
    return query


# ---------------------------------------------------------------------------
# Abstract provider
# ---------------------------------------------------------------------------
class AiProvider(ABC):
    @abstractmethod
    async def assistant_reply(
        self,
        prompt: str,
        context: list[str],
        *,
        chat_id: int,
        user_id: int | None = None,
        topic_id: int | None = None,
    ) -> str: ...

    @abstractmethod
    async def extract_user_facts(self, prompt: str, *, chat_id: int) -> str: ...

    @abstractmethod
    async def summarize(self, prompt: str, *, chat_id: int) -> str: ...


# ---------------------------------------------------------------------------
# Stub provider (fallback без AI)
# ---------------------------------------------------------------------------
class StubAiProvider(AiProvider):
    async def assistant_reply(
        self,
        prompt: str,
        context: list[str],
        *,
        chat_id: int,
        user_id: int | None = None,
        topic_id: int | None = None,
    ) -> str:
        return (
            "Я сейчас недоступен, но могу сказать: по вопросам ЖК "
            "звоните в УК «ВЕК» +7 (495) 401-60-06 или в аварийку +7 (495) 085-33-30."
        )

    async def extract_user_facts(self, prompt: str, *, chat_id: int) -> str:
        return json.dumps({"facts": []})

    async def summarize(self, prompt: str, *, chat_id: int) -> str:
        return "Краткое резюме диалога недоступно."


# ---------------------------------------------------------------------------
# OpenRouter provider
# ---------------------------------------------------------------------------
class OpenRouterProvider(AiProvider):
    def __init__(self) -> None:
        self._base_url = settings.openrouter_base_url
        self._model = settings.openrouter_model
        self._headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://jk-zhivopisny-bot",
            "X-Title": "JK Zhivopisny Bot",
        }

    async def _chat(
        self, messages: list[dict[str, str]], timeout: float = _ASSISTANT_SOFT_TIMEOUT_SECONDS
    ) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "max_tokens": 800,
            "temperature": 0.5,
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self._base_url}/chat/completions",
                headers=self._headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise RuntimeError(f"OpenRouter error {resp.status}: {body[:200]}")
                data = await resp.json()
                return data["choices"][0]["message"]["content"].strip()

    async def assistant_reply(
        self,
        prompt: str,
        context: list[str],
        *,
        chat_id: int,
        user_id: int | None = None,
        topic_id: int | None = None,
    ) -> str:
        safe_prompt = mask_personal_data(prompt)[:1000]

        system_prompt = _ASSISTANT_SYSTEM_PROMPT
        # Topic-aware контекст
        if settings.enable_topic_context:
            topic_hint = get_topic_hint(topic_id)
            if topic_hint:
                system_prompt += topic_hint

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]

        # Добавляем контекст KB/RAG
        if context:
            ctx_text = "\n\n---\n".join(context[:5])
            messages.append({
                "role": "system",
                "content": f"Контекст из базы знаний:\n{ctx_text}",
            })

        messages.append({"role": "user", "content": safe_prompt})

        return await self._chat(messages)

    async def extract_user_facts(self, prompt: str, *, chat_id: int) -> str:
        messages = [
            {"role": "system", "content": "Ты — экстрактор фактов. Отвечай только JSON."},
            {"role": "user", "content": prompt},
        ]
        return await self._chat(messages, timeout=10.0)

    async def summarize(self, prompt: str, *, chat_id: int) -> str:
        messages = [
            {"role": "system", "content": "Ты — ассистент сжатия диалогов. Отвечай кратко."},
            {"role": "user", "content": prompt},
        ]
        return await self._chat(messages, timeout=_SUMMARIZE_TIMEOUT_SECONDS)


# ---------------------------------------------------------------------------
# AiModuleClient — основной клиент с fallback-цепочкой
# ---------------------------------------------------------------------------
class AiModuleClient:
    """Оркестрирует KB → RAG → FAQ → AI → Fallback."""

    def __init__(self, provider: AiProvider) -> None:
        self._provider = provider

    async def assistant_reply(
        self,
        prompt: str,
        *,
        chat_id: int,
        user_id: int | None = None,
        topic_id: int | None = None,
        db_session=None,
    ) -> tuple[str, str]:
        """Возвращает (ответ, источник).

        Источник: resident_kb / rag / faq / ai / fallback
        """
        # 1. KB — главный источник
        from app.services.resident_kb import build_resident_answer, build_resident_context

        kb_answer = build_resident_answer(prompt)
        if kb_answer:
            logger.info(
                "ANSWER_SOURCE: source=resident_kb score=N/A prompt=%r user_id=%s topic_id=%s",
                prompt[:80], user_id, topic_id,
            )
            # Используем KB как контекст для AI, чтобы ответ звучал человечнее
            kb_context = build_resident_context(prompt, top_k=3)
            try:
                ai_reply = await asyncio.wait_for(
                    self._provider.assistant_reply(
                        prompt, kb_context,
                        chat_id=chat_id, user_id=user_id, topic_id=topic_id,
                    ),
                    timeout=_ASSISTANT_SOFT_TIMEOUT_SECONDS,
                )
                logger.info(
                    "ANSWER_SOURCE: source=resident_kb+ai prompt=%r user_id=%s topic_id=%s",
                    prompt[:80], user_id, topic_id,
                )
                return ai_reply, "resident_kb"
            except Exception as exc:
                logger.warning("AI не смог обработать KB-контекст: %s, используем KB напрямую", exc)
                return kb_answer, "resident_kb"

        # 2. RAG — сообщества
        enriched_context: list[str] = []
        if db_session is not None:
            try:
                from app.services.rag import search_rag
                from app.services.chat_history import load_context

                history = await load_context(db_session, chat_id, user_id)
                enriched_prompt = enrich_query_with_context(prompt, history)

                rag_results = await search_rag(db_session, chat_id=chat_id, query=prompt)
                enriched_context = history + rag_results
            except Exception as exc:
                logger.warning("Ошибка загрузки контекста: %s", exc)
                enriched_prompt = prompt
        else:
            enriched_prompt = prompt

        # 3. AI с контекстом
        try:
            reply = await asyncio.wait_for(
                self._provider.assistant_reply(
                    enriched_prompt, enriched_context,
                    chat_id=chat_id, user_id=user_id, topic_id=topic_id,
                ),
                timeout=_ASSISTANT_SOFT_TIMEOUT_SECONDS,
            )
            source = "ai"
            logger.info(
                "ANSWER_SOURCE: source=ai prompt=%r user_id=%s topic_id=%s",
                prompt[:80], user_id, topic_id,
            )
            return reply, source
        except asyncio.TimeoutError:
            logger.warning("AI timeout для prompt=%r", prompt[:60])
        except Exception as exc:
            logger.error("AI ошибка: %s", exc)

        # 4. Fallback
        logger.info(
            "ANSWER_SOURCE: source=fallback prompt=%r user_id=%s topic_id=%s",
            prompt[:80], user_id, topic_id,
        )
        fallback = (
            "Извини, сейчас не могу ответить точно. "
            "Позвони в УК «ВЕК»: +7 (495) 401-60-06 "
            "или в аварийку: +7 (495) 085-33-30."
        )
        return fallback, "fallback"

    async def extract_user_facts(self, prompt: str, *, chat_id: int) -> str:
        try:
            return await asyncio.wait_for(
                self._provider.extract_user_facts(prompt, chat_id=chat_id),
                timeout=10.0,
            )
        except Exception:
            return json.dumps({"is_correction": False})

    async def summarize(self, prompt: str, *, chat_id: int) -> str:
        return await self._provider.summarize(prompt, chat_id=chat_id)


# ---------------------------------------------------------------------------
# Фабрика (singleton-like)
# ---------------------------------------------------------------------------
_ai_client: AiModuleClient | None = None


def get_ai_client() -> AiModuleClient:
    global _ai_client
    if _ai_client is None:
        if settings.openrouter_api_key:
            provider: AiProvider = OpenRouterProvider()
        else:
            logger.warning("OPENROUTER_API_KEY не задан, используем StubAiProvider")
            provider = StubAiProvider()
        _ai_client = AiModuleClient(provider)
    return _ai_client
