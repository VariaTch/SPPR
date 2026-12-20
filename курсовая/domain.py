"""Профиль, каталог и сборка матрицы. Расчётный модуль сюда не ходит за данными."""

from __future__ import annotations

from dataclasses import dataclass, field

from electre import Alternative, ElectreResult, PairRelation, Threshold, solve


@dataclass(frozen=True)
class Criterion:
    key: str
    name: str
    short: str
    unit: str
    benefit: bool
    q: float
    p: float
    v: float


CRITERIA: tuple[Criterion, ...] = (
    Criterion("goal", "Совпадение с целью месяца", "Цель", "балл", True, 1, 3, 6),
    Criterion("lumbar", "Щадящесть для поясницы", "Поясница", "балл", True, 1, 3, 6),
    Criterion("tired", "Доступность уставшим", "Уставшим", "балл", True, 1, 3, 6),
    Criterion("experience", "Понятность под заявленный стаж", "Стаж", "балл", True, 1, 3, 6),
    Criterion("comfort", "Комфорт среды", "Среда", "балл", True, 1, 3, 6),
    Criterion("overload", "Риск перегруза", "Перегруз", "балл", False, 1, 2, 4),
    Criterion("price", "Стоимость месяца", "Цена", "руб.", False, 1000, 3000, 8000),
    Criterion("minutes", "Обязательное время с дорогой", "Минуты", "мин/нед", False, 30, 60, 150),
)

GOALS: tuple[tuple[str, str], ...] = (
    ("mobility", "Подвижность"),
    ("strength", "Сила"),
    ("calm", "Успокоение"),
    ("sleep", "Сон"),
)
EXPERIENCE: tuple[tuple[str, str], ...] = (
    ("first", "Первый месяц"),
    ("few", "Несколько месяцев"),
    ("regular", "Регулярная практика"),
)
GOAL_LABEL = dict(GOALS)
EXPERIENCE_LABEL = dict(EXPERIENCE)

# Сумма каждой строки 50, доли совпадают с задуманными стартовыми весами.
WEIGHT_PRESETS: dict[str, list[int]] = {
    "calm": [5, 9, 8, 4, 7, 9, 4, 4],
    "strength": [11, 5, 4, 5, 3, 8, 7, 7],
    "mobility": [10, 8, 5, 5, 4, 6, 6, 6],
    "sleep": [6, 7, 9, 3, 8, 8, 5, 4],
}


def criterion_index(key: str) -> int:
    for index, criterion in enumerate(CRITERIA):
        if criterion.key == key:
            return index
    raise KeyError(key)


def normalize(raw_weights: list[float]) -> list[float]:
    if len(raw_weights) != len(CRITERIA):
        raise ValueError("Нужны веса всех восьми критериев")
    if any(weight <= 0 for weight in raw_weights):
        raise ValueError("Веса должны быть положительными")
    total = float(sum(raw_weights))
    head = [weight / total for weight in raw_weights[:-1]]
    last = 1 - sum(head)
    if last <= 0:
        raise ValueError("Веса должны быть положительными")
    return head + [last]


@dataclass
class Profile:
    goal: str
    experience: str
    budget: float
    minutes: float
    no_heat: bool
    no_adjustments: bool
    no_inversions: bool
    protect_back: bool
    raw_weights: list[float]
    veto_lumbar: float
    veto_overload: float

    def weights(self) -> list[float]:
        return normalize(self.raw_weights)

    def thresholds(self) -> list[Threshold]:
        lumbar = min(float(self.veto_lumbar), 4.0) if self.protect_back else float(self.veto_lumbar)
        overload = float(self.veto_overload)
        limits = {"lumbar": lumbar, "overload": overload}
        result = []
        for criterion in CRITERIA:
            veto = limits.get(criterion.key, criterion.v)
            if veto > criterion.v + 1e-9:
                raise ValueError(f"Вето по критерию «{criterion.name}» можно только сузить")
            if veto < criterion.p - 1e-9:
                raise ValueError(
                    f"Вето по критерию «{criterion.name}» не может быть меньше порога предпочтения"
                )
            result.append(Threshold(criterion.q, criterion.p, veto))
        return result


def default_profile() -> Profile:
    return Profile(
        goal="calm",
        experience="few",
        budget=20000,
        minutes=400,
        no_heat=False,
        no_adjustments=False,
        no_inversions=False,
        protect_back=False,
        raw_weights=[5, 5, 5, 5, 5, 5, 5, 5],
        veto_lumbar=6,
        veto_overload=4,
    )


@dataclass
class Format:
    id: int
    name: str
    description: str
    link: str
    lumbar: float
    tired: float
    comfort: float
    overload: float
    price: float
    minutes: float
    heat: bool
    adjustments: bool
    inversions: bool
    goals: dict[str, float]
    experience: dict[str, float]
    published: bool = True

    def scores(self, goal: str, experience: str) -> tuple[float, ...]:
        return (
            float(self.goals[goal]),
            float(self.lumbar),
            float(self.tired),
            float(self.experience[experience]),
            float(self.comfort),
            float(self.overload),
            float(self.price),
            float(self.minutes),
        )

    def flag_names(self) -> list[str]:
        names = []
        if self.heat:
            names.append("жара")
        if self.adjustments:
            names.append("обязательные поправки руками")
        if self.inversions:
            names.append("перевёрнутые позы")
        return names


@dataclass
class Filters:
    price_max: float | None = None
    minutes_max: float | None = None
    lumbar_min: float | None = None

    def active(self) -> bool:
        return any(value is not None for value in (self.price_max, self.minutes_max, self.lumbar_min))


@dataclass(frozen=True)
class ProfileChanged:
    user_id: int


@dataclass(frozen=True)
class CatalogChanged:
    pass


@dataclass
class Prepared:
    kept: list[Format]
    excluded_profile: list[str] = field(default_factory=list)
    excluded_filter: list[str] = field(default_factory=list)
    result: ElectreResult | None = None
    no_published: bool = False


def dump_prepared(prepared: Prepared) -> dict:
    """Снимок расчёта без оформления страницы (цвета тепловой карты и подписи)."""
    result = prepared.result
    payload = {
        "version": 1,
        "kept_ids": [item.id for item in prepared.kept],
        "excluded_profile": list(prepared.excluded_profile),
        "excluded_filter": list(prepared.excluded_filter),
        "no_published": prepared.no_published,
        "result": None,
    }
    if result is None:
        return payload
    payload["result"] = {
        "keys": list(result.keys),
        "credibility": [list(row) for row in result.credibility],
        "vetoes": [[list(cell) for cell in row] for row in result.vetoes],
        "descending": [list(group) for group in result.descending],
        "ascending": [list(group) for group in result.ascending],
        "relations": [
            {"a": relation.a, "b": relation.b, "kind": relation.kind} for relation in result.relations
        ],
        "agreed": result.agreed,
    }
    return payload


def load_prepared(payload: dict, formats: list[Format]) -> Prepared:
    by_id = {item.id: item for item in formats}
    kept = []
    for format_id in payload.get("kept_ids", []):
        item = by_id.get(int(format_id))
        if item is not None:
            kept.append(item)
    raw = payload.get("result")
    result = None
    if raw is not None:
        result = ElectreResult(
            keys=list(raw["keys"]),
            credibility=[list(row) for row in raw["credibility"]],
            vetoes=[[tuple(cell) for cell in row] for row in raw["vetoes"]],
            descending=[list(group) for group in raw["descending"]],
            ascending=[list(group) for group in raw["ascending"]],
            relations=[
                PairRelation(item["a"], item["b"], item["kind"]) for item in raw["relations"]
            ],
            agreed=bool(raw["agreed"]),
        )
    return Prepared(
        kept=kept,
        excluded_profile=list(payload.get("excluded_profile", [])),
        excluded_filter=list(payload.get("excluded_filter", [])),
        result=result,
        no_published=bool(payload.get("no_published", False)),
    )


def prepare(profile: Profile, formats: list[Format], filters: Filters | None = None) -> Prepared:
    filters = filters or Filters()
    if profile.goal not in GOAL_LABEL:
        raise ValueError("Неизвестная цель месяца")
    if profile.experience not in EXPERIENCE_LABEL:
        raise ValueError("Неизвестный стаж")
    no_published = not any(item.published for item in formats)
    kept: list[Format] = []
    excluded_profile: list[str] = []
    for item in formats:
        if not item.published:
            continue
        reason = _profile_block_reason(item, profile)
        if reason:
            excluded_profile.append(f"{item.name} — {reason}")
            continue
        kept.append(item)
    excluded_filter: list[str] = []
    filtered: list[Format] = []
    for item in kept:
        reason = _filter_block_reason(item, filters)
        if reason:
            excluded_filter.append(f"{item.name} — {reason}")
            continue
        filtered.append(item)
    if not filtered:
        return Prepared([], excluded_profile, excluded_filter, None, no_published)
    alternatives = [
        Alternative(str(item.id), item.scores(profile.goal, profile.experience)) for item in filtered
    ]
    result = solve(
        alternatives,
        [criterion.benefit for criterion in CRITERIA],
        profile.weights(),
        profile.thresholds(),
        [criterion.name for criterion in CRITERIA],
    )
    return Prepared(filtered, excluded_profile, excluded_filter, result, no_published)


def _blocked_by_profile(item: Format, profile: Profile) -> bool:
    return _profile_block_reason(item, profile) is not None


def _blocked_by_filter(item: Format, filters: Filters) -> bool:
    return _filter_block_reason(item, filters) is not None


def _profile_block_reason(item: Format, profile: Profile) -> str | None:
    reasons: list[str] = []
    if item.price > profile.budget + 1e-9:
        reasons.append("дороже бюджета")
    if item.minutes > profile.minutes + 1e-9:
        reasons.append("больше минут, чем вы готовы")
    if profile.no_heat and item.heat:
        reasons.append("жара")
    if profile.no_adjustments and item.adjustments:
        reasons.append("обязательные поправки руками")
    if profile.no_inversions and item.inversions:
        reasons.append("перевёрнутые позы")
    return ", ".join(reasons) if reasons else None


def _filter_block_reason(item: Format, filters: Filters) -> str | None:
    reasons: list[str] = []
    if filters.price_max is not None and item.price > filters.price_max + 1e-9:
        reasons.append("дороже фильтра по цене")
    if filters.minutes_max is not None and item.minutes > filters.minutes_max + 1e-9:
        reasons.append("дольше фильтра по минутам")
    if filters.lumbar_min is not None and item.lumbar + 1e-9 < filters.lumbar_min:
        reasons.append("поясница ниже фильтра")
    return ", ".join(reasons) if reasons else None


def present(prepared: Prepared, profile: Profile) -> dict:
    by_id = {str(item.id): item for item in prepared.kept}
    criteria = [
        {"name": criterion.name, "short": criterion.short, "unit": criterion.unit, "benefit": criterion.benefit}
        for criterion in CRITERIA
    ]
    thresholds = []
    for criterion, threshold in zip(CRITERIA, profile.thresholds()):
        thresholds.append(
            {
                "name": criterion.name,
                "q": threshold.q,
                "p": threshold.p,
                "v": threshold.v,
                "benefit": criterion.benefit,
            }
        )
    weights = profile.weights()
    base = {
        "agreed": True,
        "classes": [],
        "descending": [],
        "ascending": [],
        "incomparable": [],
        "heatmap": {"headers": [], "rows": []},
        "excluded_profile": prepared.excluded_profile,
        "excluded_filter": prepared.excluded_filter,
        "weights": weights,
        "weights_equal": max(weights) - min(weights) < 1e-9,
        "thresholds": thresholds,
        "criteria": criteria,
        "entries": {},
        "relations": [],
        "empty": prepared.result is None,
        "no_published": prepared.no_published,
        "goal_label": GOAL_LABEL[profile.goal],
        "experience_label": EXPERIENCE_LABEL[profile.experience],
    }
    if prepared.result is None:
        return base
    result = prepared.result
    base["agreed"] = result.agreed
    base["classes"] = _groups(result.descending, by_id, profile) if result.agreed else []
    base["descending"] = _groups(result.descending, by_id, profile)
    base["ascending"] = _groups(result.ascending, by_id, profile)
    base["incomparable"] = _incomparable(result, by_id)
    base["heatmap"] = _heatmap(result, by_id)
    base["entries"] = {key: _entry(item, profile) for key, item in by_id.items()}
    base["relations"] = _relations(result, by_id)
    return base


def _entry(item: Format, profile: Profile) -> dict:
    return {
        "id": item.id,
        "label": item.name,
        "values": list(item.scores(profile.goal, profile.experience)),
        "description": item.description,
        "link": item.link,
        "flags": item.flag_names(),
        "price": item.price,
        "minutes": item.minutes,
        "lumbar": item.lumbar,
    }


def _groups(groups: list[list[str]], by_id: dict[str, Format], profile: Profile) -> list[list[dict]]:
    rendered = []
    for group in groups:
        rendered.append([_entry(by_id[key], profile) for key in group])
    return rendered


def _incomparable(result: ElectreResult, by_id: dict[str, Format]) -> list[dict]:
    rows = []
    for relation in result.relations:
        if relation.kind != "incomparable":
            continue
        rows.append({"a": by_id[relation.a].name, "b": by_id[relation.b].name})
    return rows


def _relations(result: ElectreResult, by_id: dict[str, Format]) -> list[dict]:
    index = {key: pos for pos, key in enumerate(result.keys)}
    rows = []
    for relation in result.relations:
        i, j = index[relation.a], index[relation.b]
        rows.append(
            {
                "a_id": relation.a,
                "b_id": relation.b,
                "a": by_id[relation.a].name,
                "b": by_id[relation.b].name,
                "kind": relation.kind,
                "credibility_ab": result.credibility[i][j],
                "credibility_ba": result.credibility[j][i],
                "veto_ab": list(result.vetoes[i][j]),
                "veto_ba": list(result.vetoes[j][i]),
            }
        )
    return rows


def _heatmap(result: ElectreResult, by_id: dict[str, Format]) -> dict:
    headers = [by_id[key].name for key in result.keys]
    rows = []
    for i, key in enumerate(result.keys):
        cells = []
        for j in range(len(result.keys)):
            vetoes = list(result.vetoes[i][j]) if i != j else []
            value = result.credibility[i][j]
            cells.append(
                {
                    "value": value,
                    "diagonal": i == j,
                    "vetoes": vetoes,
                    "light": int(round(96 - 18 * max(0.0, min(1.0, value)))),
                }
            )
        rows.append({"label": by_id[key].name, "cells": cells})
    return {"headers": headers, "rows": rows}
