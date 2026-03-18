"""Тесты расширенной базы знаний KB."""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ---------------------------------------------------------------------------
# Новые записи (Phase 1)
# ---------------------------------------------------------------------------


def test_kb_has_intercom_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Как получить ключ от домофона?")
    assert answer is not None, "KB должна найти ответ про домофон"
    assert "УК" in answer or "401-60-06" in answer


def test_kb_has_heating_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Когда включат отопление?")
    assert answer is not None, "KB должна найти ответ про отопление"
    assert "октябр" in answer.lower() or "+8" in answer or "085-33-30" in answer


def test_kb_has_water_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Нет горячей воды, что делать?")
    assert answer is not None, "KB должна найти ответ про воду"
    assert "085-33-30" in answer


def test_kb_has_delivery_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Как пустить курьера через шлагбаум?")
    assert answer is not None, "KB должна найти ответ про доставку"
    assert "курьер" in answer.lower() or "Дворецкий" in answer or "пропуск" in answer.lower()


def test_kb_has_owners_meeting_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Когда общее собрание собственников?")
    assert answer is not None, "KB должна найти ответ про собрание"
    assert "осс" in answer.lower() or "собрание" in answer.lower() or "УК" in answer


def test_kb_has_uk_app_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Как подать заявку в УК через приложение?")
    assert answer is not None, "KB должна найти ответ про приложение УК"
    assert "App Store" in answer or "Google Play" in answer or "ВЕК" in answer


def test_kb_has_playground_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Где детская площадка в жк?")
    assert answer is not None, "KB должна найти ответ про площадку"
    assert "площадк" in answer.lower() or "качели" in answer.lower()


def test_kb_has_carsharing_entry():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Можно ли оставить каршеринг на территории жк?")
    assert answer is not None, "KB должна найти ответ про каршеринг"
    assert "каршеринг" in answer.lower() or "Яндекс Драйв" in answer


# ---------------------------------------------------------------------------
# Обновлённые записи
# ---------------------------------------------------------------------------


def test_kb_guest_pass_mentions_moped():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Как пропустить мопед через шлагбаум?")
    assert answer is not None
    assert "мопед" in answer.lower() or "шлагбаум" in answer.lower()


def test_kb_shops_mentions_minimarket():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Есть ли магазин прямо в жк?")
    assert answer is not None
    assert "Первым делом" in answer or "минимаркет" in answer.lower() or "Буханка" in answer


def test_kb_about_complex_mentions_shop():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Что есть в жк живописный?")
    assert answer is not None
    assert "дом 2" in answer.lower() or "минимаркет" in answer.lower() or "Первым делом" in answer


def test_kb_contacts_mentions_intercom():
    from app.services.resident_kb import build_resident_answer

    answer = build_resident_answer("Телефон ук чтобы заказать ключ от домофона")
    assert answer is not None
    assert "401-60-06" in answer


# ---------------------------------------------------------------------------
# Поиск и скоринг
# ---------------------------------------------------------------------------


def test_kb_search_returns_results():
    from app.services.resident_kb import search_kb

    results = search_kb("шлагбаум пропуск дворецкий")
    assert len(results) > 0
    assert results[0][1] > 0.15  # score выше минимального


def test_kb_search_top_entry_for_flood():
    from app.services.resident_kb import search_kb

    results = search_kb("затопило квартиру что делать")
    assert len(results) > 0
    top_entry, score = results[0]
    assert "flood" in top_entry.id or "затопило" in top_entry.search_tags or score > 0.2


def test_kb_fuzzy_match():
    """Fuzzy matching: «домафон» (ошибка в написании) должен найти домофон."""
    from app.services.resident_kb import search_kb

    results = search_kb("домафон не работает")  # опечатка
    assert len(results) > 0


def test_kb_priority_ordering():
    """Экстренные записи (99) должны идти выше информационных (70)."""
    from app.services.resident_kb import load_resident_kb

    kb = load_resident_kb()
    priorities = {e.id: e.priority for e in kb}

    # Аварийные записи
    assert priorities.get("emergency_flood", 0) >= 95
    assert priorities.get("emergency_elevator", 0) >= 95

    # Информационные — ниже
    assert priorities.get("about_complex", 100) < 90


def test_kb_loads_all_entries():
    from app.services.resident_kb import load_resident_kb

    kb = load_resident_kb()
    assert len(kb) >= 30, f"KB должна иметь 30+ записей, найдено: {len(kb)}"


def test_kb_no_duplicate_ids():
    from app.services.resident_kb import load_resident_kb

    kb = load_resident_kb()
    ids = [e.id for e in kb]
    assert len(ids) == len(set(ids)), "В KB есть дублирующиеся ID!"


def test_kb_all_entries_have_phone_format():
    """Записи KB, содержащие реальные телефоны, должны использовать корректный формат."""
    import re
    from app.services.resident_kb import load_resident_kb

    phone_pattern = re.compile(r"[78][\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")
    # Ищем записи, где явно указан номер с кодом 495 в формате цифрами (не как текст)
    digit_phone_hint = re.compile(r"\+7\s*\(\d{3}\)")
    kb = load_resident_kb()
    for entry in kb:
        if digit_phone_hint.search(entry.answer):
            assert phone_pattern.search(entry.answer), (
                f"Запись {entry.id!r} содержит некорректный формат телефона"
            )
