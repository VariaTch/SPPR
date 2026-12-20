"""Проверочный пример из постановки и отдельный случай несравнимости."""

from __future__ import annotations

import unittest

from domain import default_profile, dump_prepared, load_prepared, prepare, present
from electre import Alternative, ElectreError, Threshold, solve
from seed_data import formats

NAMES = [item.name for item in formats()]
BENEFIT = [True, True, True, True, True, False, False, False]
WEIGHTS = [1 / 8] * 8
THRESHOLDS = (
    [Threshold(1, 3, 6)] * 5
    + [Threshold(1, 2, 4), Threshold(1000, 3000, 8000), Threshold(30, 60, 150)]
)
CRITERIA = [
    "Совпадение с целью месяца",
    "Щадящесть для поясницы",
    "Доступность уставшим",
    "Понятность под заявленный стаж",
    "Комфорт среды",
    "Риск перегруза",
    "Стоимость месяца",
    "Обязательное время с дорогой",
]


def example_result():
    profile = default_profile()
    prepared = prepare(profile, formats())
    alternatives = [
        Alternative(item.name, item.scores(profile.goal, profile.experience)) for item in formats()
    ]
    return solve(alternatives, BENEFIT, WEIGHTS, THRESHOLDS, CRITERIA), prepared


class ExampleTest(unittest.TestCase):
    def test_preorder_matches_postanovka(self):
        result, _prepared = example_result()
        self.assertTrue(result.agreed)
        classes = [sorted(group) for group in result.classes]
        self.assertEqual(
            classes,
            [
                ["Йога-нидра онлайн"],
                ["Восстановительная вечером", "Короткая практика дома", "Утренняя хатха у дома"],
                ["Аэройога"],
                ["Горячая виньяса"],
            ],
        )
        self.assertEqual(result.descending, result.ascending)
        self.assertFalse(any(relation.kind == "incomparable" for relation in result.relations))

    def test_vinyasa_veto(self):
        result, _prepared = example_result()
        index = {key: pos for pos, key in enumerate(result.keys)}
        vinyasa = index["Горячая виньяса"]
        for name in (
            "Йога-нидра онлайн",
            "Восстановительная вечером",
            "Утренняя хатха у дома",
            "Короткая практика дома",
        ):
            self.assertEqual(result.credibility[vinyasa][index[name]], 0.0)
            self.assertIn("Риск перегруза", result.vetoes[vinyasa][index[name]])
        self.assertIn("Щадящесть для поясницы", result.vetoes[vinyasa][index["Йога-нидра онлайн"]])

    def test_aerial_veto_against_nidra(self):
        result, _prepared = example_result()
        index = {key: pos for pos, key in enumerate(result.keys)}
        aerial = index["Аэройога"]
        nidra = index["Йога-нидра онлайн"]
        self.assertEqual(result.credibility[aerial][nidra], 0.0)
        self.assertIn("Щадящесть для поясницы", result.vetoes[aerial][nidra])

    def test_known_credibility_cells(self):
        result, _prepared = example_result()
        index = {key: pos for pos, key in enumerate(result.keys)}
        nidra = index["Йога-нидра онлайн"]
        home = index["Короткая практика дома"]
        aerial = index["Аэройога"]
        vinyasa = index["Горячая виньяса"]
        self.assertAlmostEqual(result.credibility[nidra][vinyasa], 1.0, places=6)
        self.assertAlmostEqual(result.credibility[nidra][home], 0.969, places=3)
        self.assertAlmostEqual(result.credibility[aerial][vinyasa], 0.969, places=3)

    def test_domain_uses_calm_and_few_months(self):
        _result, prepared = example_result()
        by_name = {item.name: item for item in prepared.kept}
        self.assertEqual(by_name["Йога-нидра онлайн"].scores("calm", "few")[0], 7)
        self.assertEqual(by_name["Йога-нидра онлайн"].scores("strength", "few")[0], 2)
        self.assertEqual(len(prepared.excluded_profile), 0)

    def test_rejects_bad_weights_and_thresholds(self):
        alt = [Alternative("a", (1,) * 8), Alternative("b", (2,) * 8)]
        with self.assertRaises(ElectreError):
            solve(alt, BENEFIT, [0.5] * 8, THRESHOLDS, CRITERIA)
        broken = list(THRESHOLDS)
        broken[0] = Threshold(3, 1, 6)
        with self.assertRaises(ElectreError):
            solve(alt, BENEFIT, WEIGHTS, broken, CRITERIA)

    def test_incomparability_when_distillations_diverge(self):
        # Нисходящая держит C и D рядом, восходящая ставит D выше C.
        # Пересечение не назначает этой паре общий порядок.
        values = {
            "A": (0, 0, 0),
            "B": (0, 0, 4),
            "C": (0, 4, 4),
            "D": (4, 8, 0),
        }
        alternatives = [Alternative(name, values[name]) for name in ("A", "B", "C", "D")]
        weights = [1 / 3, 1 / 3, 1 - 2 / 3]
        thresholds = [Threshold(1, 3, 6), Threshold(1, 3, 6), Threshold(1, 3, 6)]
        result = solve(
            alternatives,
            [True, True, True],
            weights,
            thresholds,
            ["к1", "к2", "к3"],
        )
        self.assertFalse(result.agreed)
        self.assertIsNone(result.classes)
        kinds = {tuple(sorted((relation.a, relation.b))): relation.kind for relation in result.relations}
        self.assertEqual(kinds[("C", "D")], "incomparable")

    def test_snapshot_roundtrip_without_presentation(self):
        profile = default_profile()
        catalog = formats()
        prepared = prepare(profile, catalog)
        payload = dump_prepared(prepared)
        self.assertEqual(payload["version"], 1)
        self.assertIn("kept_ids", payload)
        self.assertNotIn("heatmap", payload)
        restored = load_prepared(payload, catalog)
        view = present(restored, profile)
        self.assertTrue(view["agreed"])
        self.assertEqual(view["classes"][0][0]["label"], "Йога-нидра онлайн")
        self.assertIn("light", view["heatmap"]["rows"][0]["cells"][1])


if __name__ == "__main__":
    unittest.main()
