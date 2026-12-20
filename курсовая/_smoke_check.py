"""Быстрая проверка живого сервера."""
from __future__ import annotations

import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if not match:
        raise AssertionError("нет csrf")
    return match.group(1)


def main(base: str) -> None:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def get(path: str):
        with opener.open(base + path) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")

    def post(path: str, data: dict):
        body = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(base + path, data=body, method="POST")
        try:
            with opener.open(req) as resp:
                return resp.status, resp.read().decode("utf-8", "replace"), resp.geturl()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace"), base + path

    code, html = get("/login")
    assert code == 200 and "Вход" in html, "login"
    print("login OK")

    code, html = get("/register")
    token = csrf(html)
    email = "smoke_live@example.com"
    code, html, url = post(
        "/register", {"csrf": token, "email": email, "password": "secret12"}
    )
    if code >= 400 and "уже зарегистрирована" in html:
        code, html = get("/login")
        token = csrf(html)
        code, html, url = post(
            "/login", {"csrf": token, "email": email, "password": "secret12"}
        )
    assert "Что подходит на эту неделю" in html, (code, url, html[:400])
    assert "Йога-нидра онлайн" in html
    print("register/login+ranking OK")

    code, html = get("/format/2")
    assert "вето" in html.lower()
    print("veto card OK")

    code, html = get("/compare?ids=1&ids=3")
    assert "Щадящесть" in html
    print("compare OK")

    code, html = get("/catalog")
    assert code == 200
    print("catalog OK")

    code, html = get("/profile")
    assert "Профиль" in html
    print("profile OK")
    print("SMOKE PASS")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5055")
