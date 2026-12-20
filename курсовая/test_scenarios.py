"""Автотесты пользовательских сценариев S01–S54 из Сценарии_и_CJM_ELECTRE_йога.md."""

from __future__ import annotations

import io
import re
import tempfile
import unittest
from pathlib import Path

from app import create_app
from domain import WEIGHT_PRESETS, default_profile, prepare
from seed_data import formats, write_sample_csv


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if match is None:
        raise AssertionError("На странице нет CSRF-токена")
    return match.group(1)


def preorder_block(html: str) -> str:
    return html.split('id="excluded"', 1)[0].split('id="preorder"', 1)[1]


def excluded_block(html: str) -> str:
    if 'id="excluded"' not in html:
        return ""
    return html.split('id="excluded"', 1)[1]


class ScenarioBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.tmp.name) / "test.db", testing=True)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def register(self, email="user@example.com", password="secret1"):
        page = self.client.get("/register")
        return self.client.post(
            "/register",
            data={"csrf": csrf(page.get_data(as_text=True)), "email": email, "password": password},
            follow_redirects=True,
        )

    def login(self, email="user@example.com", password="secret1", next_url=None):
        page = self.client.get("/login")
        data = {"csrf": csrf(page.get_data(as_text=True)), "email": email, "password": password}
        if next_url:
            data["next"] = next_url
        return self.client.post("/login", data=data, follow_redirects=True)

    def logout(self):
        ranking = self.client.get("/ranking")
        token = csrf(ranking.get_data(as_text=True))
        return self.client.post("/logout", data={"csrf": token}, follow_redirects=True)

    def save_profile(self, **overrides):
        page = self.client.get("/profile")
        html = page.get_data(as_text=True)
        data = {
            "csrf": csrf(html),
            "action": "save",
            "goal": "calm",
            "experience": "few",
            "budget": "20000",
            "minutes": "400",
            "veto_lumbar": "6",
            "veto_overload": "4",
            **{f"w{index}": "5" for index in range(8)},
        }
        data.update(overrides)
        return self.client.post("/profile", data=data, follow_redirects=True)

    def format_form(self, name="Тестовый формат", **overrides):
        data = {
            "name": name,
            "description": "Описание",
            "link": "https://example.com/x",
            "lumbar": "7",
            "tired": "7",
            "comfort": "7",
            "overload": "3",
            "price": "1000",
            "minutes": "60",
            "goal_mobility": "5",
            "goal_strength": "5",
            "goal_calm": "8",
            "goal_sleep": "6",
            "exp_first": "7",
            "exp_few": "8",
            "exp_regular": "7",
            "published": "on",
        }
        data.update(overrides)
        return data


class AuthScenarios(ScenarioBase):
    """S01–S07."""

    def test_s01_register(self):
        response = self.register()
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Что подходит на эту неделю", html)
        self.assertIn("Йога-нидра онлайн", html)

    def test_s02_login(self):
        self.register()
        self.logout()
        response = self.login()
        self.assertIn("Что подходит на эту неделю", response.get_data(as_text=True))

    def test_s03_logout(self):
        self.register()
        response = self.logout()
        html = response.get_data(as_text=True)
        self.assertIn("Войти", html)
        denied = self.client.get("/ranking", follow_redirects=False)
        self.assertEqual(denied.status_code, 302)
        self.assertIn("/login", denied.headers["Location"])

    def test_s04_guest_redirect(self):
        for path in ("/profile", "/ranking", "/catalog", "/compare", "/format/1"):
            response = self.client.get(path, follow_redirects=False)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/login", response.headers["Location"], path)

    def test_s05_invalid_email(self):
        page = self.client.get("/register")
        response = self.client.post(
            "/register",
            data={"csrf": csrf(page.get_data(as_text=True)), "email": "not-an-email", "password": "secret1"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("почт", response.get_data(as_text=True).lower())

    def test_s06_bad_password(self):
        self.register()
        self.logout()
        page = self.client.get("/login")
        response = self.client.post(
            "/login",
            data={"csrf": csrf(page.get_data(as_text=True)), "email": "user@example.com", "password": "wrong"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Неверная почта или пароль", response.get_data(as_text=True))

    def test_s07_duplicate_email(self):
        self.register()
        self.logout()
        page = self.client.get("/register")
        response = self.client.post(
            "/register",
            data={"csrf": csrf(page.get_data(as_text=True)), "email": "user@example.com", "password": "secret1"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("уже зарегистрирована", response.get_data(as_text=True))


class ProfileScenarios(ScenarioBase):
    """S08–S20."""

    def setUp(self):
        super().setUp()
        self.register()

    def test_s08_primary_profile_save(self):
        response = self.save_profile(
            goal="mobility",
            experience="first",
            budget="5000",
            minutes="120",
            no_heat="on",
            protect_back="on",
        )
        html = response.get_data(as_text=True)
        self.assertIn("Профиль сохранён", html)
        self.assertIn("подвижность", html.lower())

    def test_s09_goal_weight_preset(self):
        page = self.client.get("/profile")
        response = self.client.post(
            "/profile",
            data={
                "csrf": csrf(page.get_data(as_text=True)),
                "action": "preset",
                "goal": "calm",
                "experience": "few",
                "budget": "20000",
                "minutes": "400",
                "veto_lumbar": "6",
                "veto_overload": "4",
            },
            follow_redirects=True,
        )
        html = response.get_data(as_text=True)
        self.assertIn("Профиль сохранён", html)
        # Неравные веса пресета calm → не «одинаково важны»
        self.assertNotEqual(WEIGHT_PRESETS["calm"], [5] * 8)
        self.assertNotIn("Все критерии сейчас одинаково важны", html)

    def test_s10_equal_weights(self):
        page = self.client.get("/profile")
        response = self.client.post(
            "/profile",
            data={
                "csrf": csrf(page.get_data(as_text=True)),
                "action": "equal",
                "goal": "strength",
                "experience": "regular",
                "budget": "20000",
                "minutes": "400",
                "veto_lumbar": "6",
                "veto_overload": "4",
            },
            follow_redirects=True,
        )
        self.assertIn("Все критерии сейчас одинаково важны", response.get_data(as_text=True))

    def test_s11_manual_weights(self):
        response = self.save_profile(**{f"w{i}": str(i + 1) for i in range(8)})
        html = response.get_data(as_text=True)
        self.assertIn("Профиль сохранён", html)
        self.assertNotIn("Все критерии сейчас одинаково важны", html)

    def test_s12_hard_flags(self):
        response = self.save_profile(no_heat="on", no_adjustments="on", no_inversions="on")
        html = response.get_data(as_text=True)
        dropped = excluded_block(html)
        self.assertIn("Горячая виньяса", dropped)
        self.assertIn("Аэройога", dropped)
        self.assertIn("Восстановительная вечером", dropped)
        kept = preorder_block(html)
        self.assertNotIn("Горячая виньяса", kept)

    def test_s13_stricter_lumbar_veto(self):
        response = self.save_profile(veto_lumbar="3", protect_back="on")
        self.assertIn("Профиль сохранён", response.get_data(as_text=True))

    def test_s14_stricter_overload_veto(self):
        response = self.save_profile(veto_overload="2")
        html = response.get_data(as_text=True)
        self.assertIn("Профиль сохранён", html)
        card = self.client.get("/format/2").get_data(as_text=True)
        self.assertIn("вето", card.lower())

    def test_s15_edit_recalculate(self):
        first = self.client.get("/ranking").get_data(as_text=True)
        second = self.save_profile(minutes="50", budget="2000").get_data(as_text=True)
        self.assertIn("Профиль сохранён", second)
        self.assertIn("Изменён профиль", second)
        self.assertNotEqual(preorder_block(first), preorder_block(second))

    def test_s16_change_goal(self):
        calm = self.save_profile(goal="calm").get_data(as_text=True)
        strength = self.save_profile(goal="strength").get_data(as_text=True)
        self.assertIn("успокоение", calm.lower())
        self.assertIn("сила", strength.lower())

    def test_s17_change_experience(self):
        first = self.save_profile(experience="first").get_data(as_text=True)
        regular = self.save_profile(experience="regular").get_data(as_text=True)
        self.assertIn("первый месяц", first.lower())
        self.assertIn("регулярная практика", regular.lower())

    def test_s18_zero_weight_rejected(self):
        response = self.save_profile(w0="0")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Веса должны быть положительными", response.get_data(as_text=True))

    def test_s19_negative_budget_rejected(self):
        response = self.save_profile(budget="-1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("не могут быть отрицательными", response.get_data(as_text=True))

    def test_s20_missing_goal_rejected(self):
        response = self.save_profile(goal="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Выберите цель месяца", response.get_data(as_text=True))


class HardFilterScenarios(ScenarioBase):
    """S21–S26."""

    def setUp(self):
        super().setUp()
        self.register()

    def test_s21_budget_cut(self):
        html = self.save_profile(budget="0", minutes="400").get_data(as_text=True)
        kept = preorder_block(html)
        self.assertIn("Короткая практика дома", kept)
        self.assertNotIn("Горячая виньяса", kept)
        self.assertIn("Горячая виньяса", excluded_block(html))

    def test_s22_minutes_cut(self):
        html = self.save_profile(minutes="50", budget="20000").get_data(as_text=True)
        kept = preorder_block(html)
        self.assertIn("Йога-нидра онлайн", kept)
        self.assertNotIn("Утренняя хатха у дома", kept)

    def test_s23_flag_cut(self):
        html = self.save_profile(no_heat="on", no_inversions="on").get_data(as_text=True)
        dropped = excluded_block(html)
        self.assertIn("Горячая виньяса", dropped)
        self.assertIn("Аэройога", dropped)

    def test_s24_empty_after_hard_filter(self):
        html = self.save_profile(budget="0", minutes="10", no_heat="on").get_data(as_text=True)
        self.assertIn("Под ваш запрос сейчас никого нет", html)
        self.assertIn("Ослабить ограничения в профиле", html)

    def test_s25_relax_after_empty(self):
        empty = self.save_profile(budget="0", minutes="10").get_data(as_text=True)
        self.assertIn("Под ваш запрос сейчас никого нет", empty)
        recovered = self.save_profile(budget="2000", minutes="60").get_data(as_text=True)
        self.assertIn("Йога-нидра онлайн", preorder_block(recovered))

    def test_s26_incomplete_format_not_in_matrix(self):
        # В домене prepare берёт только published с полными scores; пустые поля форма не пускает.
        # Проверяем инвариант: после снятия всех с публикации матрица пуста.
        catalog = self.client.get("/catalog")
        token = csrf(catalog.get_data(as_text=True))
        for format_id in range(1, 7):
            self.client.post(
                f"/catalog/{format_id}/publish",
                data={"csrf": token, "published": "0"},
                follow_redirects=True,
            )
            catalog = self.client.get("/catalog")
            token = csrf(catalog.get_data(as_text=True))
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("В каталоге пока нечего сравнивать", html)


class ResultScenarios(ScenarioBase):
    """S27–S38, S49–S52."""

    def setUp(self):
        super().setUp()
        self.register()

    def test_s27_preorder_visible(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Йога-нидра онлайн", preorder_block(html))
        self.assertLess(html.find("Йога-нидра онлайн"), html.find("Горячая виньяса"))

    def test_s28_indifference_class(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Безразличны друг другу", html)
        for name in ("Утренняя хатха у дома", "Восстановительная вечером", "Короткая практика дома"):
            self.assertIn(name, preorder_block(html))

    def test_s29_incomparability_ui_and_module(self):
        # На проверочном примере несравнимых пар нет; проверяем готовность UI + расчётный кейс.
        ranking_tpl = (Path(__file__).resolve().parent / "templates" / "ranking.html").read_text(encoding="utf-8")
        format_tpl = (Path(__file__).resolve().parent / "templates" / "format.html").read_text(encoding="utf-8")
        self.assertIn("Несравнимым парам сервис не назначает общий номер", ranking_tpl)
        self.assertIn("Несравнимы", format_tpl)
        from test_electre import ExampleTest

        ExampleTest().test_incomparability_when_distillations_diverge()

    def test_s30_format_card(self):
        html = self.client.get("/format/3").get_data(as_text=True)
        self.assertIn("Йога-нидра онлайн", html)
        for label in (
            "Совпадение с целью месяца",
            "Щадящесть для поясницы",
            "Риск перегруза",
            "Стоимость месяца",
        ):
            self.assertIn(label, html)

    def test_s31_veto_explained(self):
        html = self.client.get("/format/2").get_data(as_text=True)
        self.assertIn("вето: Риск перегруза", html)

    def test_s32_compare_columns(self):
        html = self.client.get("/compare?ids=1&ids=3").get_data(as_text=True)
        self.assertIn("Утренняя хатха у дома", html)
        self.assertIn("Йога-нидра онлайн", html)
        self.assertIn("Щадящесть для поясницы", html)

    def test_s32b_compare_requires_two(self):
        response = self.client.get("/compare?ids=1", follow_redirects=True)
        self.assertIn("Отметьте хотя бы два формата", response.get_data(as_text=True))

    def test_s33_filters_recompute(self):
        html = self.client.get("/ranking?lumbar_min=9").get_data(as_text=True)
        self.assertIn("Фильтр сузил матрицу", html)
        self.assertIn("Йога-нидра онлайн", preorder_block(html))
        self.assertIn("Утренняя хатха у дома", excluded_block(html))

    def test_s34_reset_filters(self):
        filtered = self.client.get("/ranking?price_max=2000").get_data(as_text=True)
        self.assertIn("Сбросить", filtered)
        reset = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Утренняя хатха у дома", preorder_block(reset))
        self.assertNotIn("Фильтр сузил матрицу", reset)

    def test_s35_credibility_heatmap(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Насколько один формат «не хуже» другого", html)
        self.assertIn("вето", html.lower())
        self.assertIn("<table", html)

    def test_s36_tie_guidance(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Безразличны друг другу и стоят на одном месте", html)

    def test_s37_return_visit(self):
        self.save_profile(goal="sleep", experience="first", budget="3000", minutes="80")
        self.logout()
        html = self.login().get_data(as_text=True)
        self.assertIn("сон", html.lower())
        self.assertIn("Что подходит на эту неделю", html)

    def test_s38_veto_trust_copy(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("преимущество по остальному его не перекрывает", html)

    def test_s49_disclaimer(self):
        for path in ("/ranking", "/profile", "/format/1"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("не ставит диагноз", html)
            self.assertIn("не заменяет врача", html)

    def test_s50_positioning_copy(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("удержится", html.lower())
        self.assertIn("лучше вообще", html.lower())

    def test_s51_cheap_vs_gentle_not_averaged_by_veto(self):
        # При равных весах виньяса с высоким перегрузом не компенсируется ценой: σ=0 к бережным.
        html = self.client.get("/format/2").get_data(as_text=True)
        self.assertIn("вето: Риск перегруза", html)
        ranking = self.client.get("/ranking").get_data(as_text=True)
        self.assertLess(ranking.find("Йога-нидра онлайн"), ranking.find("Горячая виньяса"))

    def test_s52_priority_change(self):
        before = self.save_profile(goal="calm", **{f"w{i}": "5" for i in range(8)}).get_data(as_text=True)
        after = self.save_profile(
            goal="strength",
            w0="12",
            w1="2",
            w2="2",
            w3="2",
            w4="2",
            w5="8",
            w6="2",
            w7="2",
        ).get_data(as_text=True)
        self.assertIn("сила", after.lower())
        self.assertNotEqual(preorder_block(before), preorder_block(after))


class CatalogScenarios(ScenarioBase):
    """S39–S48."""

    def setUp(self):
        super().setUp()
        self.register()

    def test_s39_catalog_list(self):
        html = self.client.get("/catalog").get_data(as_text=True)
        self.assertIn("Йога-нидра онлайн", html)
        self.assertIn("в подборе", html)

    def test_s40_add_format(self):
        page = self.client.get("/catalog/new")
        data = self.format_form(name="Вечерняя мягкая хатха")
        data["csrf"] = csrf(page.get_data(as_text=True))
        response = self.client.post("/catalog/new", data=data, follow_redirects=True)
        html = response.get_data(as_text=True)
        self.assertIn("Формат добавлен", html)
        self.assertIn("Вечерняя мягкая хатха", html)

    def test_s41_edit_format(self):
        page = self.client.get("/catalog/1/edit")
        data = self.format_form(name="Утренняя хатха у дома", lumbar="8", description="Обновлено")
        data["csrf"] = csrf(page.get_data(as_text=True))
        response = self.client.post("/catalog/1/edit", data=data, follow_redirects=True)
        self.assertIn("Формат сохранён", response.get_data(as_text=True))
        ranking = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Изменён каталог", ranking)

    def test_s42_unpublish(self):
        catalog = self.client.get("/catalog")
        response = self.client.post(
            "/catalog/3/publish",
            data={"csrf": csrf(catalog.get_data(as_text=True)), "published": "0"},
            follow_redirects=True,
        )
        self.assertIn("скрыт", response.get_data(as_text=True))
        ranking = self.client.get("/ranking").get_data(as_text=True)
        self.assertNotIn("Йога-нидра онлайн", preorder_block(ranking))

    def test_s43_republish(self):
        catalog = self.client.get("/catalog")
        token = csrf(catalog.get_data(as_text=True))
        self.client.post("/catalog/3/publish", data={"csrf": token, "published": "0"}, follow_redirects=True)
        catalog = self.client.get("/catalog")
        self.client.post(
            "/catalog/3/publish",
            data={"csrf": csrf(catalog.get_data(as_text=True)), "published": "1"},
            follow_redirects=True,
        )
        ranking = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Йога-нидра онлайн", preorder_block(ranking))

    def test_s44_import_csv(self):
        sample = Path(self.tmp.name) / "sample.csv"
        write_sample_csv(sample)
        text = sample.read_text(encoding="utf-8")
        catalog = self.client.get("/catalog")
        token = csrf(catalog.get_data(as_text=True))
        response = self.client.post(
            "/catalog/import",
            data={"csrf": token, "table": (io.BytesIO(text.encode("utf-8")), "formats.csv")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        html = response.get_data(as_text=True)
        self.assertIn("Импорт готов", html)

    def test_s45_sample_csv(self):
        response = self.client.get("/catalog/sample.csv")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("name", body)
        self.assertIn("Йога-нидра онлайн", body)

    def test_s46_import_bad_csv(self):
        catalog = self.client.get("/catalog")
        token = csrf(catalog.get_data(as_text=True))
        response = self.client.post(
            "/catalog/import",
            data={"csrf": token, "table": (io.BytesIO(b"foo,bar\n1,2\n"), "bad.csv")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn("столбц", response.get_data(as_text=True).lower())

    def test_s47_format_without_link(self):
        page = self.client.get("/catalog/new")
        data = self.format_form(name="Без ссылки", link="")
        data["csrf"] = csrf(page.get_data(as_text=True))
        response = self.client.post("/catalog/new", data=data, follow_redirects=True)
        self.assertIn("Формат добавлен", response.get_data(as_text=True))
        # Найти id нового формата через каталог
        catalog = self.client.get("/catalog").get_data(as_text=True)
        self.assertIn("Без ссылки", catalog)

    def test_s48_duplicate_name(self):
        page = self.client.get("/catalog/new")
        data = self.format_form(name="Йога-нидра онлайн")
        data["csrf"] = csrf(page.get_data(as_text=True))
        response = self.client.post("/catalog/new", data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("уже есть", response.get_data(as_text=True))


class GapAndUxScenarios(ScenarioBase):
    """S53–S54 и вспомогательные проверки покрытия."""

    def setUp(self):
        super().setUp()
        self.register()

    def test_stale_session_does_not_500(self):
        with self.client.session_transaction() as sess:
            sess["user_id"] = 999999
            sess["email"] = "ghost@example.com"
        response = self.client.get("/profile", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Internal Server Error", response.get_data(as_text=True))
        self.assertIn("Войти", response.get_data(as_text=True))

    def test_s53_share_not_implemented(self):
        html = self.client.get("/ranking").get_data(as_text=True)
        has_share = any(token in html.lower() for token in ("поделить", "share", "скопировать ссылку"))
        self.assertFalse(has_share, "S53 ожидаемо отсутствует — фиксируем как gap")

    def test_s54_responsive_css_present(self):
        css = (Path(__file__).resolve().parent / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn("@media", css)

    def test_domain_hard_filter_matches_s21_s23(self):
        profile = default_profile()
        profile.budget = 0
        profile.no_heat = True
        prepared = prepare(profile, formats())
        names = [item.name for item in prepared.kept]
        self.assertEqual(names, ["Короткая практика дома"])


if __name__ == "__main__":
    unittest.main()
