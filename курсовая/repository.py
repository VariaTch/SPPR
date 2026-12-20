"""SQLite-хранилище профилей, каталога, снимка предпорядка и журнала событий."""

from __future__ import annotations

import contextvars
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from domain import EXPERIENCE, GOALS, Format, Profile

_current: contextvars.ContextVar[sqlite3.Connection] = contextvars.ContextVar("db_conn")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id),
    goal TEXT NOT NULL,
    experience TEXT NOT NULL,
    budget REAL NOT NULL,
    minutes REAL NOT NULL,
    no_heat INTEGER NOT NULL,
    no_adjustments INTEGER NOT NULL,
    no_inversions INTEGER NOT NULL,
    protect_back INTEGER NOT NULL,
    raw_weights TEXT NOT NULL,
    veto_lumbar REAL NOT NULL,
    veto_overload REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS formats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    link TEXT NOT NULL,
    lumbar REAL NOT NULL,
    tired REAL NOT NULL,
    comfort REAL NOT NULL,
    overload REAL NOT NULL,
    price REAL NOT NULL,
    minutes REAL NOT NULL,
    heat INTEGER NOT NULL,
    adjustments INTEGER NOT NULL,
    inversions INTEGER NOT NULL,
    goal_mobility REAL NOT NULL,
    goal_strength REAL NOT NULL,
    goal_calm REAL NOT NULL,
    goal_sleep REAL NOT NULL,
    exp_first REAL NOT NULL,
    exp_few REAL NOT NULL,
    exp_regular REAL NOT NULL,
    published INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rankings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id),
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def bind(conn: sqlite3.Connection):
    return _current.set(conn)


def unbind(token) -> None:
    _current.reset(token)


def current() -> sqlite3.Connection:
    return _current.get()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    row = conn.execute("SELECT COUNT(*) AS n FROM formats").fetchone()
    if row["n"] == 0:
        from seed_data import formats

        for item in formats():
            insert_format(conn, item)


def insert_user(conn: sqlite3.Connection, email: str, password_hash: str) -> int:
    try:
        cursor = conn.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email, password_hash),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError("Такая почта уже зарегистрирована") from exc
    return int(cursor.lastrowid)


def get_user_by_email(conn: sqlite3.Connection, email: str):
    return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(conn: sqlite3.Connection, user_id: int):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def list_user_ids(conn: sqlite3.Connection) -> list[int]:
    rows = conn.execute("SELECT id FROM users ORDER BY id").fetchall()
    return [int(row["id"]) for row in rows]


def save_profile(conn: sqlite3.Connection, user_id: int, profile: Profile) -> None:
    payload = (
        user_id,
        profile.goal,
        profile.experience,
        profile.budget,
        profile.minutes,
        int(profile.no_heat),
        int(profile.no_adjustments),
        int(profile.no_inversions),
        int(profile.protect_back),
        json.dumps(profile.raw_weights),
        profile.veto_lumbar,
        profile.veto_overload,
    )
    conn.execute(
        """
        INSERT INTO profiles (
            user_id, goal, experience, budget, minutes,
            no_heat, no_adjustments, no_inversions, protect_back,
            raw_weights, veto_lumbar, veto_overload
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            goal = excluded.goal,
            experience = excluded.experience,
            budget = excluded.budget,
            minutes = excluded.minutes,
            no_heat = excluded.no_heat,
            no_adjustments = excluded.no_adjustments,
            no_inversions = excluded.no_inversions,
            protect_back = excluded.protect_back,
            raw_weights = excluded.raw_weights,
            veto_lumbar = excluded.veto_lumbar,
            veto_overload = excluded.veto_overload
        """,
        payload,
    )


def get_profile(conn: sqlite3.Connection, user_id: int) -> Profile:
    row = conn.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        raise LookupError("Профиль не найден")
    return Profile(
        goal=row["goal"],
        experience=row["experience"],
        budget=row["budget"],
        minutes=row["minutes"],
        no_heat=bool(row["no_heat"]),
        no_adjustments=bool(row["no_adjustments"]),
        no_inversions=bool(row["no_inversions"]),
        protect_back=bool(row["protect_back"]),
        raw_weights=json.loads(row["raw_weights"]),
        veto_lumbar=row["veto_lumbar"],
        veto_overload=row["veto_overload"],
    )


def _format_from_row(row: sqlite3.Row) -> Format:
    return Format(
        id=int(row["id"]),
        name=row["name"],
        description=row["description"],
        link=row["link"],
        lumbar=row["lumbar"],
        tired=row["tired"],
        comfort=row["comfort"],
        overload=row["overload"],
        price=row["price"],
        minutes=row["minutes"],
        heat=bool(row["heat"]),
        adjustments=bool(row["adjustments"]),
        inversions=bool(row["inversions"]),
        goals={key: row[f"goal_{key}"] for key, _label in GOALS},
        experience={key: row[f"exp_{key}"] for key, _label in EXPERIENCE},
        published=bool(row["published"]),
    )


def list_formats(conn: sqlite3.Connection) -> list[Format]:
    rows = conn.execute("SELECT * FROM formats ORDER BY id").fetchall()
    return [_format_from_row(row) for row in rows]


def get_format(conn: sqlite3.Connection, format_id: int) -> Format | None:
    row = conn.execute("SELECT * FROM formats WHERE id = ?", (format_id,)).fetchone()
    if row is None:
        return None
    return _format_from_row(row)


def get_format_by_name(conn: sqlite3.Connection, name: str) -> Format | None:
    row = conn.execute("SELECT * FROM formats WHERE name = ?", (name,)).fetchone()
    if row is None:
        return None
    return _format_from_row(row)


def _format_values(item: Format) -> tuple:
    return (
        item.name,
        item.description,
        item.link,
        item.lumbar,
        item.tired,
        item.comfort,
        item.overload,
        item.price,
        item.minutes,
        int(item.heat),
        int(item.adjustments),
        int(item.inversions),
        item.goals["mobility"],
        item.goals["strength"],
        item.goals["calm"],
        item.goals["sleep"],
        item.experience["first"],
        item.experience["few"],
        item.experience["regular"],
        int(item.published),
    )


def insert_format(conn: sqlite3.Connection, item: Format) -> int:
    try:
        cursor = conn.execute(
            """
            INSERT INTO formats (
                name, description, link, lumbar, tired, comfort, overload, price, minutes,
                heat, adjustments, inversions,
                goal_mobility, goal_strength, goal_calm, goal_sleep,
                exp_first, exp_few, exp_regular, published
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _format_values(item),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError("Формат с таким названием уже есть") from exc
    return int(cursor.lastrowid)


def update_format(conn: sqlite3.Connection, item: Format) -> None:
    try:
        conn.execute(
            """
            UPDATE formats SET
                name = ?, description = ?, link = ?, lumbar = ?, tired = ?, comfort = ?,
                overload = ?, price = ?, minutes = ?, heat = ?, adjustments = ?, inversions = ?,
                goal_mobility = ?, goal_strength = ?, goal_calm = ?, goal_sleep = ?,
                exp_first = ?, exp_few = ?, exp_regular = ?, published = ?
            WHERE id = ?
            """,
            (*_format_values(item), item.id),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError("Формат с таким названием уже есть") from exc


def set_published(conn: sqlite3.Connection, format_id: int, published: bool) -> None:
    conn.execute("UPDATE formats SET published = ? WHERE id = ?", (int(published), format_id))


def save_ranking(conn: sqlite3.Connection, user_id: int, payload: str) -> None:
    stamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    conn.execute(
        """
        INSERT INTO rankings (user_id, payload, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
        """,
        (user_id, payload, stamp),
    )


def get_ranking(conn: sqlite3.Connection, user_id: int) -> str | None:
    row = conn.execute("SELECT payload FROM rankings WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    return row["payload"]


def add_event(conn: sqlite3.Connection, name: str, payload: str) -> None:
    stamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    conn.execute(
        "INSERT INTO events (name, payload, created_at) VALUES (?, ?, ?)",
        (name, payload, stamp),
    )


def recent_events(conn: sqlite3.Connection, user_id: int, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        """
        SELECT name, payload, created_at FROM events
        WHERE name = 'CatalogChanged' OR (name = 'ProfileChanged' AND payload = ?)
        ORDER BY id DESC
        LIMIT ?
        """,
        (str(user_id), limit),
    ).fetchall()
    labels = {
        "ProfileChanged": "Изменён профиль",
        "CatalogChanged": "Изменён каталог",
    }
    return [
        {"name": row["name"], "label": labels.get(row["name"], row["name"]), "created_at": row["created_at"]}
        for row in rows
    ]
