"""Разбор HTTP-форм. Адаптер вызывает отсюда, в сценарий уходят объекты домена."""

from __future__ import annotations

import csv
import io

from domain import CRITERIA, EXPERIENCE_LABEL, GOAL_LABEL, WEIGHT_PRESETS, Filters, Format, Profile


def clean_email(value: str) -> str:
    email = value.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@") or " " in email:
        raise ValueError("Введите почту")
    return email


def profile_from_form(form) -> Profile:
    action = form.get("action", "save")
    goal = form.get("goal", "")
    experience = form.get("experience", "")
    if goal not in GOAL_LABEL:
        raise ValueError("Выберите цель месяца")
    if experience not in EXPERIENCE_LABEL:
        raise ValueError("Выберите стаж")
    if action == "equal":
        raw = [5, 5, 5, 5, 5, 5, 5, 5]
    elif action == "preset":
        raw = list(WEIGHT_PRESETS[goal])
    else:
        raw = []
        for index in range(len(CRITERIA)):
            raw.append(_number(form.get(f"w{index}", ""), CRITERIA[index].name))
            if raw[-1] <= 0:
                raise ValueError("Веса должны быть положительными")
    veto_lumbar = _number(form.get("veto_lumbar", ""), "Вето по пояснице")
    veto_overload = _number(form.get("veto_overload", ""), "Вето по перегрузу")
    profile = Profile(
        goal=goal,
        experience=experience,
        budget=_number(form.get("budget", ""), "Бюджет"),
        minutes=_number(form.get("minutes", ""), "Минуты в неделю"),
        no_heat=_checked(form, "no_heat"),
        no_adjustments=_checked(form, "no_adjustments"),
        no_inversions=_checked(form, "no_inversions"),
        protect_back=_checked(form, "protect_back"),
        raw_weights=raw,
        veto_lumbar=veto_lumbar,
        veto_overload=veto_overload,
    )
    if profile.budget < 0 or profile.minutes < 0:
        raise ValueError("Бюджет и время не могут быть отрицательными")
    profile.thresholds()
    profile.weights()
    return profile


def filters_from_args(args) -> Filters:
    return Filters(
        price_max=_optional(args.get("price_max", ""), "Цена не выше"),
        minutes_max=_optional(args.get("minutes_max", ""), "Минут не больше"),
        lumbar_min=_optional(args.get("lumbar_min", ""), "Щадящесть не ниже"),
    )


def format_from_form(form, format_id: int = 0) -> Format:
    goals = {
        "mobility": _score(form.get("goal_mobility", ""), "Подвижность"),
        "strength": _score(form.get("goal_strength", ""), "Сила"),
        "calm": _score(form.get("goal_calm", ""), "Успокоение"),
        "sleep": _score(form.get("goal_sleep", ""), "Сон"),
    }
    experience = {
        "first": _score(form.get("exp_first", ""), "Первый месяц"),
        "few": _score(form.get("exp_few", ""), "Несколько месяцев"),
        "regular": _score(form.get("exp_regular", ""), "Регулярная практика"),
    }
    name = form.get("name", "").strip()
    if not name:
        raise ValueError("Введите название формата")
    return Format(
        id=format_id,
        name=name,
        description=form.get("description", "").strip(),
        link=form.get("link", "").strip(),
        lumbar=_score(form.get("lumbar", ""), "Щадящесть для поясницы"),
        tired=_score(form.get("tired", ""), "Доступность уставшим"),
        comfort=_score(form.get("comfort", ""), "Комфорт среды"),
        overload=_score(form.get("overload", ""), "Риск перегруза"),
        price=_nonnegative(form.get("price", ""), "Стоимость месяца"),
        minutes=_nonnegative(form.get("minutes", ""), "Обязательное время"),
        heat=_checked(form, "heat"),
        adjustments=_checked(form, "adjustments"),
        inversions=_checked(form, "inversions"),
        goals=goals,
        experience=experience,
        published=_checked(form, "published") if format_id else True,
    )


def parse_csv(text: str) -> list[Format]:
    if not text.strip():
        raise ValueError("Файл пустой")
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None:
        raise ValueError("В таблице нет заголовка")
    fields = {name.strip(): name for name in reader.fieldnames}
    required = [
        "name",
        "lumbar",
        "tired",
        "comfort",
        "overload",
        "price",
        "minutes",
        "goal_mobility",
        "goal_strength",
        "goal_calm",
        "goal_sleep",
        "exp_first",
        "exp_few",
        "exp_regular",
    ]
    missing = [name for name in required if name not in fields]
    if missing:
        raise ValueError("В таблице нет столбцов: " + ", ".join(missing))
    items = []
    for line_no, row in enumerate(reader, start=2):
        def cell(key: str, default: str = "") -> str:
            source = fields.get(key)
            if source is None:
                return default
            value = row.get(source)
            return "" if value is None else str(value).strip()

        try:
            item = Format(
                id=0,
                name=cell("name"),
                description=cell("description"),
                link=cell("link"),
                lumbar=_score(cell("lumbar"), "Щадящесть для поясницы"),
                tired=_score(cell("tired"), "Доступность уставшим"),
                comfort=_score(cell("comfort"), "Комфорт среды"),
                overload=_score(cell("overload"), "Риск перегруза"),
                price=_number(cell("price"), "Стоимость месяца"),
                minutes=_number(cell("minutes"), "Обязательное время"),
                heat=_as_bool(cell("heat")),
                adjustments=_as_bool(cell("adjustments")),
                inversions=_as_bool(cell("inversions")),
                goals={
                    "mobility": _score(cell("goal_mobility"), "Подвижность"),
                    "strength": _score(cell("goal_strength"), "Сила"),
                    "calm": _score(cell("goal_calm"), "Успокоение"),
                    "sleep": _score(cell("goal_sleep"), "Сон"),
                },
                experience={
                    "first": _score(cell("exp_first"), "Первый месяц"),
                    "few": _score(cell("exp_few"), "Несколько месяцев"),
                    "regular": _score(cell("exp_regular"), "Регулярная практика"),
                },
                published=True if "published" not in fields else _as_bool(cell("published", "1")),
            )
        except ValueError as exc:
            raise ValueError(f"Строка {line_no}: {exc}") from exc
        if not item.name:
            raise ValueError(f"Строка {line_no}: нет названия")
        if item.price < 0 or item.minutes < 0:
            raise ValueError(f"Строка {line_no}: цена и время не могут быть отрицательными")
        items.append(item)
    if not items:
        raise ValueError("В таблице нет строк")
    return items


def _checked(form, name: str) -> bool:
    return form.get(name) in {"on", "1", "true", "да"}


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "да"}


def _optional(raw: str, label: str):
    if raw is None or str(raw).strip() == "":
        return None
    return _number(raw, label)


def _score(raw: str, label: str) -> float:
    value = _number(raw, label)
    if not 0 <= value <= 10:
        raise ValueError(f"«{label}» должно быть от 0 до 10")
    return value


def _nonnegative(raw: str, label: str) -> float:
    value = _number(raw, label)
    if value < 0:
        raise ValueError(f"«{label}» не может быть отрицательным")
    return value


def _number(raw: str, label: str) -> float:
    text = str(raw).strip().replace(" ", "").replace(",", ".")
    if text == "":
        raise ValueError(f"Заполните поле «{label}»")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Поле «{label}» должно быть числом") from exc
    if value != value or value in {float("inf"), float("-inf")}:
        raise ValueError(f"Поле «{label}» должно быть числом")
    return value
