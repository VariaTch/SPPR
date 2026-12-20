"""Шесть форматов проверочного примера.

Столбец цели «успокоение» и столбец стажа «несколько месяцев»
совпадают с таблицей в постановке. Остальные цели и стажи нужны,
чтобы смена профиля меняла матрицу.
"""

from __future__ import annotations

import csv
from pathlib import Path

from domain import Format


def formats() -> list[Format]:
    specs = [
        {
            "name": "Утренняя хатха у дома",
            "description": "Спокойное утро в студии рядом с домом. Без жары.",
            "link": "https://example.com/hatha",
            "lumbar": 7,
            "tired": 8,
            "comfort": 8,
            "overload": 3,
            "price": 4500,
            "minutes": 150,
            "heat": False,
            "adjustments": False,
            "inversions": False,
            "goals": {"mobility": 8, "strength": 7, "calm": 8, "sleep": 6},
            "experience": {"first": 7, "few": 8, "regular": 8},
        },
        {
            "name": "Горячая виньяса",
            "description": "Быстрый поток в нагретом зале.",
            "link": "https://example.com/vinyasa",
            "lumbar": 3,
            "tired": 4,
            "comfort": 3,
            "overload": 8,
            "price": 5500,
            "minutes": 180,
            "heat": True,
            "adjustments": False,
            "inversions": False,
            "goals": {"mobility": 7, "strength": 9, "calm": 6, "sleep": 3},
            "experience": {"first": 3, "few": 6, "regular": 8},
        },
        {
            "name": "Йога-нидра онлайн",
            "description": "Лежачая практика онлайн. Коротко и без дороги.",
            "link": "https://example.com/nidra",
            "lumbar": 10,
            "tired": 10,
            "comfort": 10,
            "overload": 1,
            "price": 1500,
            "minutes": 40,
            "heat": False,
            "adjustments": False,
            "inversions": False,
            "goals": {"mobility": 4, "strength": 2, "calm": 7, "sleep": 10},
            "experience": {"first": 9, "few": 9, "regular": 8},
        },
        {
            "name": "Восстановительная вечером",
            "description": "Долгие позы с опорами вечером. Преподаватель поправляет руками.",
            "link": "https://example.com/restore",
            "lumbar": 9,
            "tired": 7,
            "comfort": 9,
            "overload": 2,
            "price": 5000,
            "minutes": 160,
            "heat": False,
            "adjustments": True,
            "inversions": False,
            "goals": {"mobility": 7, "strength": 3, "calm": 8, "sleep": 9},
            "experience": {"first": 8, "few": 8, "regular": 7},
        },
        {
            "name": "Аэройога",
            "description": "Занятие в гамаке. Часть поз перевёрнутые.",
            "link": "https://example.com/aerial",
            "lumbar": 4,
            "tired": 5,
            "comfort": 6,
            "overload": 6,
            "price": 7000,
            "minutes": 140,
            "heat": False,
            "adjustments": False,
            "inversions": True,
            "goals": {"mobility": 8, "strength": 6, "calm": 5, "sleep": 3},
            "experience": {"first": 4, "few": 5, "regular": 7},
        },
        {
            "name": "Короткая практика дома",
            "description": "Короткие видео дома. Бесплатно и без зала.",
            "link": "https://example.com/home",
            "lumbar": 7,
            "tired": 9,
            "comfort": 8,
            "overload": 3,
            "price": 0,
            "minutes": 60,
            "heat": False,
            "adjustments": False,
            "inversions": False,
            "goals": {"mobility": 6, "strength": 5, "calm": 6, "sleep": 7},
            "experience": {"first": 8, "few": 6, "regular": 5},
        },
    ]
    items = []
    for index, spec in enumerate(specs, start=1):
        items.append(Format(id=index, published=True, **spec))
    return items


def write_sample_csv(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "name",
        "description",
        "link",
        "lumbar",
        "tired",
        "comfort",
        "overload",
        "price",
        "minutes",
        "heat",
        "adjustments",
        "inversions",
        "goal_mobility",
        "goal_strength",
        "goal_calm",
        "goal_sleep",
        "exp_first",
        "exp_few",
        "exp_regular",
        "published",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in formats():
            writer.writerow(
                {
                    "name": item.name,
                    "description": item.description,
                    "link": item.link,
                    "lumbar": item.lumbar,
                    "tired": item.tired,
                    "comfort": item.comfort,
                    "overload": item.overload,
                    "price": item.price,
                    "minutes": item.minutes,
                    "heat": int(item.heat),
                    "adjustments": int(item.adjustments),
                    "inversions": int(item.inversions),
                    "goal_mobility": item.goals["mobility"],
                    "goal_strength": item.goals["strength"],
                    "goal_calm": item.goals["calm"],
                    "goal_sleep": item.goals["sleep"],
                    "exp_first": item.experience["first"],
                    "exp_few": item.experience["few"],
                    "exp_regular": item.experience["regular"],
                    "published": int(item.published),
                }
            )
