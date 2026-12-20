"""Unit of Work: одна транзакция на команду и события после commit."""

from __future__ import annotations

import contextvars
import sqlite3

import bus
import repository

_current: contextvars.ContextVar["UnitOfWork"] = contextvars.ContextVar("uow")


class UnitOfWork:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.events: list = []
        self._token = None
        self._repo_token = None
        self._committed = False

    def __enter__(self) -> "UnitOfWork":
        self._token = _current.set(self)
        self._repo_token = repository.bind(self.conn)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is not None or not self._committed:
                # Чтение без commit тоже откатывается — незафиксированных изменений нет.
                self.rollback()
        finally:
            if self._repo_token is not None:
                repository.unbind(self._repo_token)
            if self._token is not None:
                _current.reset(self._token)
            self.conn.close()

    def add_event(self, event) -> None:
        self.events.append(event)

    def commit(self) -> None:
        # Сначала фиксируем команду, потом побочные пересчёты по событиям.
        self.conn.commit()
        events = list(self.events)
        self.events.clear()
        for event in events:
            bus.handle(event)
        if events:
            self.conn.commit()
        self._committed = True

    def rollback(self) -> None:
        self.conn.rollback()
        self.events.clear()
        self._committed = False


def current() -> UnitOfWork:
    return _current.get()
