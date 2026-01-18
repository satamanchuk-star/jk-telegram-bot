"""Why: keep human-readable topic labels in one place."""
from __future__ import annotations

from app.config import settings

TOPIC_LABELS: dict[int, str] = {
    settings.topic_rules: "Правила",
    settings.topic_important: "Важное",
    settings.topic_buildings_41_42: "Корпуса 41/42",
    settings.topic_building_2: "Корпус 2",
    settings.topic_building_3: "Корпус 3",
    settings.topic_complaints: "Жалобы",
    settings.topic_rides: "Поездки",
    settings.topic_smoke: "Курилка",
    settings.topic_pets: "Питомцы",
    settings.topic_repair: "Ремонт",
    settings.topic_realty: "Недвижимость",
    settings.topic_parents: "Родители",
    settings.topic_ads: "Объявления",
    settings.topic_games: "Игры",
    settings.topic_gate: "Шлагбаум",
    settings.topic_services: "Сервисы",
    settings.topic_uk: "УК",
    settings.topic_neighbors: "Соседи",
    settings.topic_market: "Маркет",
    settings.topic_duplex: "Дуплекс",
}
