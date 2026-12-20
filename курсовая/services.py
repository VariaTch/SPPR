"""Сценарии приложения: профиль, каталог и пересчёт по событиям."""

from __future__ import annotations

import json

from werkzeug.security import check_password_hash, generate_password_hash

import forms
import repository
import unit_of_work
from domain import (
    CatalogChanged,
    Filters,
    Format,
    Profile,
    ProfileChanged,
    default_profile,
    dump_prepared,
    load_prepared,
    prepare,
    present,
)


def wire() -> None:
    import bus

    bus.wire(
        {
            ProfileChanged: [rebuild_user],
            CatalogChanged: [rebuild_all],
        }
    )


def register_user(email: str, password: str) -> int:
    email = forms.clean_email(email)
    if len(password) < 6:
        raise ValueError("Пароль должен быть не короче 6 символов")
    uow = unit_of_work.current()
    user_id = repository.insert_user(uow.conn, email, generate_password_hash(password))
    repository.save_profile(uow.conn, user_id, default_profile())
    uow.add_event(ProfileChanged(user_id))
    uow.commit()
    return user_id


def authenticate(email: str, password: str) -> int:
    email = forms.clean_email(email)
    row = repository.get_user_by_email(unit_of_work.current().conn, email)
    if row is None or not check_password_hash(row["password_hash"], password):
        raise ValueError("Неверная почта или пароль")
    return int(row["id"])


def update_profile(user_id: int, profile: Profile) -> None:
    uow = unit_of_work.current()
    repository.save_profile(uow.conn, user_id, profile)
    uow.add_event(ProfileChanged(user_id))
    uow.commit()


def save_new_format(item: Format) -> int:
    uow = unit_of_work.current()
    if repository.get_format_by_name(uow.conn, item.name):
        raise ValueError("Формат с таким названием уже есть")
    format_id = repository.insert_format(uow.conn, item)
    uow.add_event(CatalogChanged())
    uow.commit()
    return format_id


def save_existing_format(item: Format) -> None:
    uow = unit_of_work.current()
    other = repository.get_format_by_name(uow.conn, item.name)
    if other is not None and other.id != item.id:
        raise ValueError("Формат с таким названием уже есть")
    repository.update_format(uow.conn, item)
    uow.add_event(CatalogChanged())
    uow.commit()


def publish(format_id: int, published: bool) -> None:
    uow = unit_of_work.current()
    if repository.get_format(uow.conn, format_id) is None:
        raise LookupError("Формат не найден")
    repository.set_published(uow.conn, format_id, published)
    uow.add_event(CatalogChanged())
    uow.commit()


def import_csv(text: str) -> tuple[int, int]:
    rows = forms.parse_csv(text)
    uow = unit_of_work.current()
    created = 0
    updated = 0
    for item in rows:
        existing = repository.get_format_by_name(uow.conn, item.name)
        if existing is None:
            repository.insert_format(uow.conn, item)
            created += 1
        else:
            item.id = existing.id
            repository.update_format(uow.conn, item)
            updated += 1
    uow.add_event(CatalogChanged())
    uow.commit()
    return created, updated


def ranking_for(user_id: int, filters: Filters) -> dict:
    """Чтение: фильтр считает на лету, иначе поднимает снимок без записи в базу."""
    conn = unit_of_work.current().conn
    profile = repository.get_profile(conn, user_id)
    formats = repository.list_formats(conn)
    if filters.active():
        view = present(prepare(profile, formats, filters), profile)
        view["live_filter"] = True
        return view
    payload = repository.get_ranking(conn, user_id)
    if payload is None:
        raise LookupError("Предпорядок ещё не посчитан")
    view = present(load_prepared(json.loads(payload), formats), profile)
    view["live_filter"] = False
    return view


def events_for(user_id: int) -> list[dict]:
    return repository.recent_events(unit_of_work.current().conn, user_id)


def rebuild_user(event: ProfileChanged) -> None:
    conn = unit_of_work.current().conn
    repository.add_event(conn, "ProfileChanged", str(event.user_id))
    store_ranking(conn, event.user_id)


def rebuild_all(_event: CatalogChanged) -> None:
    conn = unit_of_work.current().conn
    repository.add_event(conn, "CatalogChanged", "")
    for user_id in repository.list_user_ids(conn):
        store_ranking(conn, user_id)


def store_ranking(conn, user_id: int) -> None:
    profile = repository.get_profile(conn, user_id)
    prepared = prepare(profile, repository.list_formats(conn))
    repository.save_ranking(conn, user_id, json.dumps(dump_prepared(prepared), ensure_ascii=False))


def card_pairs(view: dict, format_id: int) -> list[dict]:
    fid = str(format_id)
    pairs = []
    for relation in view.get("relations", []):
        if fid not in (relation["a_id"], relation["b_id"]):
            continue
        if relation["a_id"] == fid:
            mine = _direction(relation, "ab")
            theirs = _direction(relation, "ba")
            other = relation["b"]
            other_id = relation["b_id"]
            own_name = relation["a"]
        else:
            mine = _direction(relation, "ba")
            theirs = _direction(relation, "ab")
            other = relation["a"]
            other_id = relation["a_id"]
            own_name = relation["b"]
        pairs.append(
            {
                "other": other,
                "other_id": other_id,
                "note": _pair_note(relation, fid),
                "mine_line": f"«{own_name} не хуже {other}»",
                "their_line": f"«{other} не хуже {own_name}»",
                "mine": mine,
                "theirs": theirs,
            }
        )
    pairs.sort(key=lambda item: item["other"])
    return pairs


def _direction(relation: dict, side: str) -> dict:
    return {
        "credibility": relation[f"credibility_{side}"],
        "vetoes": relation[f"veto_{side}"],
    }


def _pair_note(relation: dict, fid: str) -> str:
    if relation["kind"] == "indifference":
        return "безразличны"
    if relation["kind"] == "incomparable":
        return "несравнимы"
    preferred = relation["a_id"] if relation["kind"] == "a_preferred" else relation["b_id"]
    if preferred == fid:
        return "строго предпочтительнее"
    return "уступает"
