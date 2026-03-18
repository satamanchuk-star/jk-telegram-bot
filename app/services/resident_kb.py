"""Сервис канонической базы знаний ЖК «Живописный».

Принцип: KB — главный источник правды. Бот отвечает только тем, что есть в KB.
"""
from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_KB_PATH = Path(__file__).parent.parent.parent / "data" / "resident_kb.json"

# ---------------------------------------------------------------------------
# Стоп-слова (не несут смысловой нагрузки)
# ---------------------------------------------------------------------------
_STOP_WORDS = frozenset(
    "а и в на с к о по за из у от до при как что же ли бы не то да "
    "это он она оно они мы вы я ты мне вам нам им есть был была были будет "
    "когда где как если можно нельзя хочу надо нужно который которая которое".split()
)

# ---------------------------------------------------------------------------
# Ключевые слова — два уровня бонусов
# ---------------------------------------------------------------------------
_CRITICAL_KEYWORDS = frozenset(
    {
        "шлагбаум", "дворецкий", "пропуск", "гостевой",
        "аварийка", "аварийную", "затопило", "протечка",
        "лифт", "лифте", "застрял",
        "едс", "112",
    }
)  # +0.3

_STRONG_KEYWORDS = frozenset(
    {
        "ук", "век", "управляющая",
        "видеонаблюдение", "камер", "крепость24",
        "гранлайн", "интернет",
        "мособлеирц", "показания", "счётчик",
        "участковый", "полиция",
        "правила", "поликлиника",
        "школа", "садик", "метро",
        "парковка", "мусор", "домофон",
        "отопление", "вода", "батарея",
    }
)  # +0.15


# ---------------------------------------------------------------------------
# Структура записи KB
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ResidentKbEntry:
    id: str
    category: str
    question_patterns: tuple[str, ...]
    answer: str
    search_tags: tuple[str, ...]
    priority: int
    aliases: tuple[str, ...]
    source: str
    updated_at: str


# ---------------------------------------------------------------------------
# Кэш токенов записей
# ---------------------------------------------------------------------------
_ENTRY_TOKEN_CACHE: dict[str, frozenset[str]] = {}


def _tokenize(text: str) -> list[str]:
    """Приводит текст к списку токенов без стоп-слов."""
    tokens = re.findall(r"[а-яёa-z0-9]+", text.lower())
    return [t for t in tokens if t not in _STOP_WORDS and len(t) >= 2]


def _entry_tokens(entry: ResidentKbEntry) -> frozenset[str]:
    """Все токены записи (вопросы + теги + aliases + answer)."""
    parts = (
        list(entry.question_patterns)
        + list(entry.search_tags)
        + list(entry.aliases)
        + [entry.category]
        + _tokenize(entry.answer)[:50]  # первые 50 токенов ответа
    )
    return frozenset(_tokenize(" ".join(parts)))


def _get_cached_entry_tokens(entry: ResidentKbEntry) -> frozenset[str]:
    if entry.id not in _ENTRY_TOKEN_CACHE:
        _ENTRY_TOKEN_CACHE[entry.id] = _entry_tokens(entry)
    return _ENTRY_TOKEN_CACHE[entry.id]


# ---------------------------------------------------------------------------
# Fuzzy-matching (Левенштейн ≤ 2)
# ---------------------------------------------------------------------------
def _bounded_levenshtein(a: str, b: str, max_dist: int = 2) -> int:
    """Расстояние Левенштейна с ранним выходом при превышении max_dist."""
    if abs(len(a) - len(b)) > max_dist:
        return max_dist + 1
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        if min(curr) > max_dist:
            return max_dist + 1
        prev = curr
    return prev[len(b)]


def _is_exact_or_fuzzy_match(normalized_query: str, entry: ResidentKbEntry) -> bool:
    """Точное вхождение или fuzzy-match (Левенштейн ≤ 2) по patterns/aliases/tags."""
    lowered = normalized_query.lower()
    patterns = [*entry.question_patterns, *entry.aliases, *entry.search_tags]
    for pattern in patterns:
        pattern_lower = pattern.lower()
        if pattern_lower in lowered:
            return True
        # Fuzzy для длинных слов
        if len(pattern_lower) >= 6:
            for word in _tokenize(normalized_query):
                if len(word) >= 5 and _bounded_levenshtein(word, pattern_lower) <= 2:
                    return True
    return False


# ---------------------------------------------------------------------------
# Загрузка KB
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def load_resident_kb() -> tuple[ResidentKbEntry, ...]:
    _ENTRY_TOKEN_CACHE.clear()
    try:
        raw = json.loads(_KB_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.error("Не удалось загрузить KB: %s", exc)
        return ()

    entries = []
    for item in raw:
        entries.append(
            ResidentKbEntry(
                id=item["id"],
                category=item.get("category", ""),
                question_patterns=tuple(item.get("question_patterns", [])),
                answer=item["answer"],
                search_tags=tuple(item.get("search_tags", [])),
                priority=item.get("priority", 50),
                aliases=tuple(item.get("aliases", [])),
                source=item.get("source", ""),
                updated_at=item.get("updated_at", ""),
            )
        )
    logger.info("KB загружена: %d записей", len(entries))
    return tuple(entries)


def reload_kb() -> None:
    """Принудительная перезагрузка KB (очищает lru_cache)."""
    load_resident_kb.cache_clear()
    _ENTRY_TOKEN_CACHE.clear()


# ---------------------------------------------------------------------------
# Скоринг
# ---------------------------------------------------------------------------
def _score_entry(query_tokens: list[str], entry: ResidentKbEntry) -> float:
    """TF-IDF-подобный скор + бонусы за ключевые слова + priority."""
    entry_tokens = _get_cached_entry_tokens(entry)
    if not entry_tokens or not query_tokens:
        return 0.0

    # Пересечение токенов
    matches = sum(1 for t in query_tokens if t in entry_tokens)
    if matches == 0:
        return 0.0

    # Базовый jaccard
    union = len(entry_tokens | set(query_tokens))
    score = matches / math.sqrt(union + 1)

    # Бонус за критические ключевые слова
    for t in query_tokens:
        if t in _CRITICAL_KEYWORDS:
            score += 0.3
        elif t in _STRONG_KEYWORDS:
            score += 0.15

    # Нормализованный priority
    score += entry.priority / 1000.0

    return score


# ---------------------------------------------------------------------------
# Публичный API
# ---------------------------------------------------------------------------
def search_kb(query: str, top_k: int = 3, min_score: float = 0.15) -> list[tuple[ResidentKbEntry, float]]:
    """Возвращает top_k наиболее релевантных записей KB с их скорами."""
    kb = load_resident_kb()
    if not kb:
        return []

    normalized = query.lower().strip()
    query_tokens = _tokenize(normalized)

    results: list[tuple[ResidentKbEntry, float]] = []
    for entry in kb:
        # Точное/fuzzy совпадение — бонус
        score = _score_entry(query_tokens, entry)
        if _is_exact_or_fuzzy_match(normalized, entry):
            score += 0.25
        if score >= min_score:
            results.append((entry, score))

    results.sort(key=lambda x: x[1], reverse=True)
    return results[:top_k]


def build_resident_answer(
    query: str,
    min_score: float = 0.15,
) -> Optional[str]:
    """Возвращает лучший ответ из KB или None, если ничего не нашлось."""
    results = search_kb(query, top_k=1, min_score=min_score)
    if not results:
        return None
    entry, score = results[0]
    logger.info(
        "KB_MATCH: id=%s score=%.3f query=%r",
        entry.id, score, query[:60],
    )
    return entry.answer


def build_resident_context(query: str, top_k: int = 3) -> list[str]:
    """Возвращает список ответов из KB для передачи в RAG/AI как контекст."""
    results = search_kb(query, top_k=top_k)
    return [entry.answer for entry, _score in results]
