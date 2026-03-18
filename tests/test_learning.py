"""Тесты сервиса автокоррекции."""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_is_likely_correction_detects_net_eto():
    from app.services.learning import is_likely_correction

    assert is_likely_correction("Нет, это неправильно", "Аптека на Лесной")


def test_is_likely_correction_detects_correction_phrase():
    from app.services.learning import is_likely_correction

    assert is_likely_correction(
        "Нет, аптека на Сухановской, а не на Лесной",
        "Аптека на Лесной",
    )


def test_is_likely_correction_detects_na_samom_dele():
    from app.services.learning import is_likely_correction

    assert is_likely_correction("Вообще-то телефон уже другой", "Телефон УК: 123-45-67")


def test_is_likely_correction_detects_uzhe_ne_rabotaet():
    from app.services.learning import is_likely_correction

    assert is_likely_correction("Магазин уже не работает там", "Магазин на первом этаже")


def test_is_likely_correction_ignores_thanks():
    from app.services.learning import is_likely_correction

    assert not is_likely_correction("Спасибо!", "Аптека на Лесной")


def test_is_likely_correction_ignores_short():
    from app.services.learning import is_likely_correction

    assert not is_likely_correction("Нет", "Что-то")


def test_is_likely_correction_ignores_unrelated():
    from app.services.learning import is_likely_correction

    assert not is_likely_correction("Когда будет собрание жильцов?", "Информация об УК")


def test_is_likely_correction_detects_ne_tak():
    from app.services.learning import is_likely_correction

    assert is_likely_correction("Не так, нужно сначала открыть вкладку настроек", "Откройте раздел главного меню")


def test_is_likely_correction_detects_nomer_smenil():
    from app.services.learning import is_likely_correction

    assert is_likely_correction("Номер сменил, теперь звони на 8 800 123-45-67", "Телефон диспетчера: 123")
