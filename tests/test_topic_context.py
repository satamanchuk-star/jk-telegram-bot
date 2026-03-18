"""Тесты topic-aware контекста."""
from __future__ import annotations

import os
import sys

import pytest

# Добавляем корень проекта в sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_topic_hint_returns_empty_for_none():
    from app.services.ai_module import get_topic_hint

    assert get_topic_hint(None) == ""


def test_topic_hint_returns_empty_for_unknown():
    from app.services.ai_module import get_topic_hint

    assert get_topic_hint(999999) == ""


def test_topic_hint_returns_gate_context_when_configured(monkeypatch):
    """Если topic_gate настроен — подсказка содержит «шлагбаум»."""
    import app.config as cfg_module
    import app.services.ai_module as ai_module

    # Сбрасываем кэш маппинга
    ai_module._TOPIC_CONTEXT_MAP = {}

    monkeypatch.setattr(cfg_module.settings, "topic_gate", 42)
    hint = ai_module.get_topic_hint(42)

    assert "шлагбаум" in hint.lower(), f"Ожидался 'шлагбаум' в подсказке, получили: {hint!r}"
    assert "Шлагбаум" in hint


def test_topic_hint_contains_topic_name_for_parents(monkeypatch):
    import app.config as cfg_module
    import app.services.ai_module as ai_module

    ai_module._TOPIC_CONTEXT_MAP = {}
    monkeypatch.setattr(cfg_module.settings, "topic_parents", 77)

    hint = ai_module.get_topic_hint(77)
    assert "Мамы и папы" in hint or "мамы" in hint.lower()


def test_topic_hint_for_smoke_allows_humor(monkeypatch):
    import app.config as cfg_module
    import app.services.ai_module as ai_module

    ai_module._TOPIC_CONTEXT_MAP = {}
    monkeypatch.setattr(cfg_module.settings, "topic_smoke", 99)

    hint = ai_module.get_topic_hint(99)
    assert hint != ""  # Курилка: неформальный топик, подсказка должна быть


def test_all_topic_ids_none_returns_empty_map(monkeypatch):
    """Если все topic_id = None — маппинг пустой, все подсказки пустые."""
    import app.config as cfg_module
    import app.services.ai_module as ai_module

    ai_module._TOPIC_CONTEXT_MAP = {}
    for attr in [
        "topic_gate", "topic_repair", "topic_complaints", "topic_pets",
        "topic_parents", "topic_realty", "topic_rides", "topic_services",
        "topic_uk", "topic_smoke", "topic_market", "topic_neighbors",
    ]:
        monkeypatch.setattr(cfg_module.settings, attr, None)

    # Любой topic_id → пусто
    assert ai_module.get_topic_hint(1) == ""
    assert ai_module.get_topic_hint(100) == ""
