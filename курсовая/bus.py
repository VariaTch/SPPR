"""Шина событий в процессе. Пересчёт подписывается на неё при старте приложения."""

from __future__ import annotations

handlers: dict[type, list] = {}


def wire(mapping: dict[type, list]) -> None:
    handlers.clear()
    handlers.update(mapping)


def handle(event) -> None:
    for handler in handlers.get(type(event), []):
        handler(event)
