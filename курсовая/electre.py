"""ELECTRE III без базы и интерфейса.

Правила совпадают с разделом 2 постановки: согласие, несогласие и вето,
достоверность пары, две дистилляции и их пересечение.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class ElectreError(ValueError):
    """Вход модуля не удовлетворяет правилам постановки."""


@dataclass(frozen=True)
class Threshold:
    q: float
    p: float
    v: float


@dataclass(frozen=True)
class Alternative:
    key: str
    values: tuple[float, ...]


@dataclass(frozen=True)
class PairRelation:
    a: str
    b: str
    kind: str  # a_preferred, b_preferred, indifference, incomparable


@dataclass
class ElectreResult:
    keys: list[str]
    credibility: list[list[float]]
    vetoes: list[list[tuple[str, ...]]]
    descending: list[list[str]]
    ascending: list[list[str]]
    relations: list[PairRelation] = field(default_factory=list)
    agreed: bool = True

    @property
    def classes(self) -> list[list[str]] | None:
        if self.agreed:
            return self.descending
        return None


def s_threshold(lam: float) -> float:
    return 0.3 - 0.15 * lam


def solve(
    alternatives: list[Alternative],
    benefit: list[bool],
    weights: list[float],
    thresholds: list[Threshold],
    criterion_names: list[str],
) -> ElectreResult:
    if not alternatives:
        return ElectreResult([], [], [], [], [], [], True)

    _validate(alternatives, benefit, weights, thresholds, criterion_names)
    values = [alt.values for alt in alternatives]
    keys = [alt.key for alt in alternatives]
    n = len(alternatives)
    m = len(weights)
    credibility = [[0.0] * n for _ in range(n)]
    vetoes: list[list[tuple[str, ...]]] = [[() for _ in range(n)] for _ in range(n)]

    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            cred, veto = _credibility(values, i, j, benefit, weights, thresholds, criterion_names)
            credibility[i][j] = cred
            vetoes[i][j] = tuple(veto)

    descending = _distill(credibility, n, "down")
    ascending = _distill(credibility, n, "up")
    desc_keys = [[keys[i] for i in group] for group in descending]
    asc_keys = [[keys[i] for i in group] for group in ascending]
    place_d = _places(desc_keys)
    place_u = _places(asc_keys)
    relations = []
    for i in range(n):
        for j in range(i + 1, n):
            relations.append(_relation(keys[i], keys[j], place_d, place_u))
    agreed = _same_partition(desc_keys, asc_keys)
    return ElectreResult(keys, credibility, vetoes, desc_keys, asc_keys, relations, agreed)


def _validate(alternatives, benefit, weights, thresholds, criterion_names) -> None:
    m = len(criterion_names)
    if not (len(benefit) == len(weights) == len(thresholds) == m):
        raise ElectreError("Число критериев, весов, направлений и порогов не совпадает")
    if any(w <= 0 for w in weights):
        raise ElectreError("Веса должны быть положительными")
    if abs(sum(weights) - 1) > 1e-6:
        raise ElectreError("Сумма весов должна быть равна 1")
    for threshold in thresholds:
        if not (0 <= threshold.q <= threshold.p <= threshold.v):
            raise ElectreError("Для каждого критерия нужно 0 ≤ q ≤ p ≤ v")
    seen = set()
    for alt in alternatives:
        if alt.key in seen:
            raise ElectreError("Ключи альтернатив должны быть уникальными")
        seen.add(alt.key)
        if len(alt.values) != m:
            raise ElectreError("В строке альтернативы не хватает оценок")
        if any(value is None or value != value for value in alt.values):
            raise ElectreError("В столбце критерия есть пустое значение")


def _lag(values, i: int, j: int, k: int, benefit: list[bool]) -> float:
    """Насколько i хуже j по критерию k. Положительное значение — отставание i."""
    if benefit[k]:
        return values[j][k] - values[i][k]
    return values[i][k] - values[j][k]


def _concordance(lag: float, threshold: Threshold) -> float:
    if lag <= threshold.q:
        return 1.0
    if lag >= threshold.p:
        return 0.0
    span = threshold.p - threshold.q
    if span == 0:
        return 0.0
    return (threshold.p - lag) / span


def _discordance(lag: float, threshold: Threshold) -> float:
    if lag >= threshold.v:
        return 1.0
    if lag <= threshold.p:
        return 0.0
    span = threshold.v - threshold.p
    if span == 0:
        return 1.0
    return (lag - threshold.p) / span


def _credibility(values, i, j, benefit, weights, thresholds, names):
    parts = []
    discordances = []
    veto = []
    for k, threshold in enumerate(thresholds):
        lag = _lag(values, i, j, k, benefit)
        parts.append(weights[k] * _concordance(lag, threshold))
        disc = _discordance(lag, threshold)
        discordances.append(disc)
        if disc >= 1 - 1e-12:
            veto.append(names[k])
    agreement = sum(parts)
    if veto:
        return 0.0, veto
    cred = agreement
    for disc in discordances:
        if disc > agreement + 1e-15:
            cred *= (1 - disc) / (1 - agreement)
    return cred, veto


def _distill(credibility: list[list[float]], n: int, direction: str) -> list[list[int]]:
    remaining = list(range(n))
    groups: list[list[int]] = []
    while remaining:
        chosen = _extreme_class(credibility, remaining, direction)
        groups.append(chosen)
        chosen_set = set(chosen)
        remaining = [index for index in remaining if index not in chosen_set]
    if direction == "up":
        groups.reverse()
    return groups


def _extreme_class(credibility, idxs: list[int], direction: str, depth: int = 0) -> list[int]:
    if len(idxs) <= 1:
        return list(idxs)
    lam1, beats = _cut(credibility, idxs)
    qual = {index: 0 for index in idxs}
    for left in idxs:
        for right in idxs:
            if left != right and (left, right) in beats:
                qual[left] += 1
                qual[right] -= 1
    target = max(qual.values()) if direction == "down" else min(qual.values())
    chosen = [index for index in idxs if abs(qual[index] - target) < 1e-9]
    internal = any((left, right) in beats for left in chosen for right in chosen if left != right)
    if internal and len(chosen) < len(idxs) and depth < 16:
        return _extreme_class(credibility, chosen, direction, depth + 1)
    return chosen


def _cut(credibility, idxs: list[int]):
    vals = [credibility[i][j] for i in idxs for j in idxs if i != j]
    lam0 = max(vals) if vals else 0.0
    limit = lam0 - s_threshold(lam0)
    below = [value for value in vals if value < limit - 1e-12]
    lam1 = max(below) if below else 0.0
    beats = set()
    for i in idxs:
        for j in idxs:
            if i == j:
                continue
            direct = credibility[i][j]
            reverse = credibility[j][i]
            if direct > lam1 + 1e-12 and direct > reverse + s_threshold(direct) - 1e-12:
                beats.add((i, j))
    return lam1, beats


def _places(groups: list[list[str]]) -> dict[str, int]:
    place = {}
    for index, group in enumerate(groups, start=1):
        for key in group:
            place[key] = index
    return place


def _relation(a: str, b: str, place_d: dict[str, int], place_u: dict[str, int]) -> PairRelation:
    ad, bd = place_d[a], place_d[b]
    au, bu = place_u[a], place_u[b]
    if ad == bd and au == bu:
        return PairRelation(a, b, "indifference")
    a_better = ad <= bd and au <= bu and (ad < bd or au < bu)
    b_better = bd <= ad and bu <= au and (bd < ad or bu < au)
    if a_better:
        return PairRelation(a, b, "a_preferred")
    if b_better:
        return PairRelation(a, b, "b_preferred")
    return PairRelation(a, b, "incomparable")


def _same_partition(left: list[list[str]], right: list[list[str]]) -> bool:
    if len(left) != len(right):
        return False
    return all(set(a) == set(b) for a, b in zip(left, right))
