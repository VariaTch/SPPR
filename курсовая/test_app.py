"""Сквозной сценарий: регистрация, событие, предпорядок, фильтр, карточка, сравнение."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from app import create_app


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if match is None:
        raise AssertionError("На странице нет CSRF-токена")
    return match.group(1)


class ServiceFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.tmp.name) / "test.db", testing=True)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_example_ranking_filters_card_and_compare(self):
        page = self.client.get("/register")
        response = self.client.post(
            "/register",
            data={"csrf": csrf(page.get_data(as_text=True)), "email": "yoga@example.com", "password": "secret1"},
            follow_redirects=True,
        )
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Безразличны друг другу", html)
        self.assertIn("Изменён профиль", html)
        self.assertLess(html.find("Йога-нидра онлайн"), html.find("Горячая виньяса"))
        self.assertLess(html.find("Аэройога"), html.find("Горячая виньяса"))
        preorder = html.split('id="excluded"', 1)[0].split('id="preorder"', 1)[1]
        self.assertIn("Короткая практика дома", preorder)
        self.assertIn("Утренняя хатха у дома", preorder)

        card = self.client.get("/format/2")
        card_html = card.get_data(as_text=True)
        self.assertIn("Горячая виньяса", card_html)
        self.assertIn("вето: Риск перегруза", card_html)

        compared = self.client.get("/compare?ids=1&ids=3")
        compared_html = compared.get_data(as_text=True)
        self.assertIn("Утренняя хатха у дома", compared_html)
        self.assertIn("Йога-нидра онлайн", compared_html)
        self.assertIn("Щадящесть для поясницы", compared_html)
        self.assertIn("class=\"best\"", compared_html)

        profile = self.client.get("/profile")
        profile_html = profile.get_data(as_text=True)
        saved = self.client.post(
            "/profile",
            data={
                "csrf": csrf(profile_html),
                "action": "save",
                "goal": "calm",
                "experience": "few",
                "budget": "20000",
                "minutes": "400",
                "no_heat": "on",
                "veto_lumbar": "6",
                "veto_overload": "4",
                **{f"w{index}": "5" for index in range(8)},
            },
            follow_redirects=True,
        )
        saved_html = saved.get_data(as_text=True)
        kept = saved_html.split('id="excluded"', 1)[0].split('id="preorder"', 1)[1]
        dropped = saved_html.split('id="excluded"', 1)[1]
        self.assertNotIn("Горячая виньяса", kept)
        self.assertIn("Горячая виньяса", dropped)
        self.assertIn("Не вошли из-за ограничений профиля", dropped)
        self.assertIn("Изменён профиль", saved_html)

        filtered = self.client.get("/ranking?lumbar_min=9")
        filtered_html = filtered.get_data(as_text=True)
        self.assertIn("Фильтр сузил матрицу", filtered_html)
        self.assertIn("Убраны фильтром", filtered_html)
        self.assertIn("Утренняя хатха у дома", filtered_html.split('id="excluded"', 1)[1])
        self.assertIn("Йога-нидра онлайн", filtered_html.split('id="preorder"', 1)[1])

        catalog = self.client.get("/catalog")
        hidden = self.client.post(
            "/catalog/3/publish",
            data={"csrf": csrf(catalog.get_data(as_text=True)), "published": "0"},
            follow_redirects=True,
        )
        self.assertIn("скрыт", hidden.get_data(as_text=True))
        after = self.client.get("/ranking").get_data(as_text=True)
        self.assertIn("Изменён каталог", after)
        self.assertNotIn("Йога-нидра онлайн", after.split('id="excluded"', 1)[0].split('id="preorder"', 1)[1])


if __name__ == "__main__":
    unittest.main()
