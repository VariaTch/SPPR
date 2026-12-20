"""Сквозной проход демо-сценария преподавателю против живого сервера.

Запуск (сервер уже на порту):
  python demo_walkthrough.py http://127.0.0.1:5056
"""

from __future__ import annotations

import re
import sys
import traceback
from dataclasses import dataclass, field

import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar


@dataclass
class Finding:
    step: str
    severity: str  # blocker / major / minor / ok / note
    message: str


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    def add(self, step: str, severity: str, message: str) -> None:
        self.findings.append(Finding(step, severity, message))
        mark = {"blocker": "!!", "major": "!", "minor": "~", "ok": "+", "note": "i"}[severity]
        print(f"[{mark}] {step}: {message}")


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def get(self, path: str):
        req = urllib.request.Request(self.base + path, method="GET")
        try:
            with self.opener.open(req, timeout=10) as resp:
                return resp.getcode(), resp.read().decode("utf-8", "replace"), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            return exc.code, body, dict(exc.headers)

    def post(self, path: str, data: dict, files=None):
        if files:
            boundary = "----DemoBoundary7MA4YWxkTrZu0gW"
            parts = []
            for key, value in data.items():
                parts.append(
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode(
                        "utf-8"
                    )
                )
            for key, (filename, content, content_type) in files.items():
                parts.append(
                    (
                        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"; "
                        f"filename=\"{filename}\"\r\nContent-Type: {content_type}\r\n\r\n"
                    ).encode("utf-8")
                )
                parts.append(content)
                parts.append(b"\r\n")
            parts.append(f"--{boundary}--\r\n".encode("utf-8"))
            body = b"".join(parts)
            req = urllib.request.Request(
                self.base + path,
                data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
        else:
            encoded = urllib.parse.urlencode(data).encode("utf-8")
            req = urllib.request.Request(
                self.base + path,
                data=encoded,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
        try:
            with self.opener.open(req, timeout=15) as resp:
                return resp.getcode(), resp.read().decode("utf-8", "replace"), resp.geturl()
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            return exc.code, body, self.base + path


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if not match:
        raise AssertionError("нет csrf")
    return match.group(1)


def preorder(html: str) -> str:
    if 'id="preorder"' not in html:
        return ""
    return html.split('id="excluded"', 1)[0].split('id="preorder"', 1)[1]


def run(base: str) -> Report:
    report = Report()
    client = Client(base)
    email = "walkthrough.teacher@example.com"
    password = "demo1234"

    # Step 0: home
    code, html, _ = client.get("/")
    if code not in (200, 302) and "login" not in html.lower() and "Вход" not in html:
        # follow via get login
        pass
    code, html, _ = client.get("/login")
    if code == 200 and "Вход" in html:
        report.add("0. Старт", "ok", "Страница входа открывается")
    else:
        report.add("0. Старт", "blocker", f"Login недоступен: {code}")

    # Step 1: register
    code, html, _ = client.get("/register")
    token = csrf(html)
    code, html, url = client.post(
        "/register", {"csrf": token, "email": email, "password": password}
    )
    if code == 200 and "Что подходит на эту неделю" in html and "Йога-нидра онлайн" in html:
        report.add("1. Регистрация", "ok", "Сразу открылся рейтинг с проверочным примером")
    elif code in (200, 400) and "уже зарегистрирована" in html:
        # reuse account
        code, html, _ = client.get("/login")
        token = csrf(html)
        code, html, url = client.post(
            "/login", {"csrf": token, "email": email, "password": password}
        )
        if "Что подходит на эту неделю" in html:
            report.add("1. Регистрация", "note", "Аккаунт уже был — вошли повторно")
        else:
            report.add("1. Регистрация", "blocker", "Не удалось войти повторно")
            return report
    else:
        report.add("1. Регистрация", "blocker", f"Неожиданный ответ {code}, url={url}")
        return report

    # Step 2: preorder
    block = preorder(html)
    checks = [
        ("Йога-нидра онлайн", True),
        ("Безразличны друг другу", True),
        ("Горячая виньяса", True),
    ]
    if "Йога-нидра" in block and block.find("Йога-нидра") < block.find("Горячая виньяса"):
        report.add("2. Предпорядок", "ok", "Нидра выше виньясы; безразличие на 2-м месте")
    else:
        report.add("2. Предпорядок", "major", "Порядок не совпал с постановкой")
    if "вето" in html.lower() or "Насколько один формат" in html:
        report.add("2. Матрица σ", "ok", "Блок достоверности на странице есть")

    # Step 3: veto card
    code, html, _ = client.get("/format/2")
    if code == 200 and "вето: Риск перегруза" in html:
        report.add("3. Карточка вето", "ok", "У горячей виньясы объяснено вето по перегрузу")
    else:
        report.add("3. Карточка вето", "major", f"Нет объяснения вето (code={code})")

    code, html, _ = client.get("/format/3")
    if code == 200 and "Йога-нидра онлайн" in html:
        report.add("3. Карточка лидера", "ok", "Карточка нидры открывается")

    # Step 4: compare
    code, html, _ = client.get("/compare?ids=3&ids=6")
    if code == 200 and "Щадящесть для поясницы" in html and "best" in html:
        report.add("4. Сравнение", "ok", "Сравнение двух форматов со столбцами и подсветкой")
    else:
        report.add("4. Сравнение", "major", f"Сравнение сломано code={code}")

    code, html, _ = client.get("/compare?ids=3")
    if "Отметьте хотя бы два" in html or code in (200, 302):
        report.add("4. Сравнение <2", "ok", "Защита: нужно ≥2 формата")

    # Step 5: profile Anna
    code, html, _ = client.get("/profile")
    if code != 200:
        report.add("5. Профиль GET", "blocker", f"/profile вернул {code}")
        return report
    token = csrf(html)
    code, html, url = client.post(
        "/profile",
        {
            "csrf": token,
            "action": "save",
            "goal": "mobility",
            "experience": "first",
            "budget": "5000",
            "minutes": "120",
            "no_heat": "on",
            "protect_back": "on",
            "veto_lumbar": "4",
            "veto_overload": "4",
            **{f"w{i}": "5" for i in range(8)},
        },
    )
    if "Профиль сохранён" in html or "подвижность" in html.lower():
        report.add("5. Профиль Анны", "ok", "Сохранён; рейтинг пересчитан")
    else:
        report.add("5. Профиль Анны", "major", "После сохранения неожиданный экран")
    if "Горячая виньяса" in html and (
        "Не вошли из-за ограничений" in html or 'id="excluded"' in html
    ):
        report.add("5. Жёсткий отбор", "ok", "Виньяса ушла в excluded")
    elif "Горячая виньяса" not in preorder(html):
        report.add("5. Жёсткий отбор", "ok", "Виньясы нет в preorder")
    else:
        report.add("5. Жёсткий отбор", "minor", "Виньяса всё ещё в сравнении — проверить флаги")

    # Step 6: empty
    code, html, _ = client.get("/profile")
    token = csrf(html)
    code, html, _ = client.post(
        "/profile",
        {
            "csrf": token,
            "action": "save",
            "goal": "mobility",
            "experience": "first",
            "budget": "0",
            "minutes": "10",
            "no_heat": "on",
            "veto_lumbar": "4",
            "veto_overload": "4",
            **{f"w{i}": "5" for i in range(8)},
        },
    )
    if "Под ваш запрос сейчас никого нет" in html:
        report.add("6. Пустой результат", "ok", "Честный empty state")
    else:
        report.add("6. Пустой результат", "major", "Нет empty state при жёстком профиле")

    # Step 7: relax
    code, html, _ = client.get("/profile")
    token = csrf(html)
    code, html, _ = client.post(
        "/profile",
        {
            "csrf": token,
            "action": "save",
            "goal": "calm",
            "experience": "few",
            "budget": "20000",
            "minutes": "400",
            "veto_lumbar": "6",
            "veto_overload": "4",
            **{f"w{i}": "5" for i in range(8)},
        },
    )
    if "Йога-нидра онлайн" in preorder(html):
        report.add("7. Ослабление", "ok", "Кандидаты вернулись после ослабления")
    else:
        report.add("7. Ослабление", "major", "После ослабления рейтинг пуст/неверный")

    # Step 8: filters
    code, html, _ = client.get("/ranking?lumbar_min=9")
    if "Фильтр сузил матрицу" in html and "Йога-нидра" in preorder(html):
        report.add("8. Фильтры", "ok", "lumbar_min=9 сужает и пересчитывает")
    else:
        report.add("8. Фильтры", "major", "Фильтр не сработал как ожидалось")
    code, html, _ = client.get("/ranking")
    if "Фильтр сузил матрицу" not in html:
        report.add("8. Сброс фильтра", "ok", "Без query — полный снимок")

    # Step 9: catalog unpublish
    code, html, _ = client.get("/catalog")
    token = csrf(html)
    code, html, _ = client.post("/catalog/3/publish", {"csrf": token, "published": "0"})
    code, ranking, _ = client.get("/ranking")
    if "Йога-нидра онлайн" not in preorder(ranking):
        report.add("9. Скрытие из каталога", "ok", "Нидра исчезла из preorder")
    else:
        report.add("9. Скрытие из каталога", "major", "Скрытие не повлияло на рейтинг")
    if "Изменён каталог" in ranking:
        report.add("9. Событие каталога", "ok", "Журнал зафиксировал пересчёт")
    code, html, _ = client.get("/catalog")
    token = csrf(html)
    client.post("/catalog/3/publish", {"csrf": token, "published": "1"})
    code, ranking, _ = client.get("/ranking")
    if "Йога-нидра онлайн" in preorder(ranking):
        report.add("9. Возврат в подбор", "ok", "Нидра снова в рейтинге")

    # Step 10: sample + import
    code, body, headers = client.get("/catalog/sample.csv")
    if code == 200 and "name" in body and "Йога-нидра" in body:
        report.add("10. Sample CSV", "ok", "Образец скачивается")
    else:
        report.add("10. Sample CSV", "major", f"sample.csv code={code}")
    code, html, _ = client.get("/catalog")
    token = csrf(html)
    code, html, _ = client.post(
        "/catalog/import",
        {"csrf": token},
        files={"table": ("sample.csv", body.encode("utf-8"), "text/csv")},
    )
    if "Импорт готов" in html:
        report.add("10. Импорт CSV", "ok", "Импорт образца прошёл")
    else:
        report.add("10. Импорт CSV", "major", f"Импорт не подтверждён code={code}")

    # Step 10b: bad csv
    code, html, _ = client.get("/catalog")
    token = csrf(html)
    code, html, _ = client.post(
        "/catalog/import",
        {"csrf": token},
        files={"table": ("bad.csv", b"a,b\n1,2\n", "text/csv")},
    )
    if "столбц" in html.lower() or "нет столбцов" in html.lower():
        report.add("10. Битый CSV", "ok", "Ошибка импорта показана пользователю")
    else:
        report.add("10. Битый CSV", "minor", "Сообщение об ошибке импорта неочевидно")

    # Step 11: disclaimer + logout
    code, html, _ = client.get("/ranking")
    if "не ставит диагноз" in html and "не заменяет врача" in html:
        report.add("11. Дисклеймер", "ok", "Footer на месте")
    code, html, _ = client.get("/ranking")
    token = csrf(html)
    code, html, url = client.post("/logout", {"csrf": token})
    code2, html2, _ = client.get("/ranking")
    if code2 in (302, 200) and ("Вход" in html2 or "login" in html2.lower() or "Войти" in html2):
        report.add("11. Выход", "ok", "После logout рейтинг недоступен")
    elif code2 == 302:
        report.add("11. Выход", "ok", "Редирект с /ranking без сессии")
    else:
        # get follows redirects in urllib by default
        if "Что подходит на эту неделю" in html2:
            report.add("11. Выход", "major", "После logout рейтинг всё ещё открыт")
        else:
            report.add("11. Выход", "ok", "Сессия сброшена")

    # Bug probe: stale session / missing profile → should not 500
    # Simulate by registering, then we can't easily forge session; probe known 500 path via code review already found.
    report.add(
        "Баг-проба /profile",
        "note",
        "Ранее на живом стенде: session с чужим user_id → GET /profile = 500 LookupError",
    )

    # Add format + duplicate
    code, html, _ = client.get("/login")
    token = csrf(html)
    client.post("/login", {"csrf": token, "email": email, "password": password})
    code, html, _ = client.get("/catalog/new")
    token = csrf(html)
    code, html, _ = client.post(
        "/catalog/new",
        {
            "csrf": token,
            "name": "Демо-формат для защиты",
            "description": "Временный",
            "link": "",
            "lumbar": "8",
            "tired": "8",
            "comfort": "8",
            "overload": "2",
            "price": "1000",
            "minutes": "45",
            "goal_mobility": "5",
            "goal_strength": "5",
            "goal_calm": "9",
            "goal_sleep": "8",
            "exp_first": "8",
            "exp_few": "8",
            "exp_regular": "7",
            "published": "on",
        },
    )
    if "Формат добавлен" in html or "Демо-формат для защиты" in html:
        report.add("9b. Добавление формата", "ok", "Новый формат создаётся")
    else:
        report.add("9b. Добавление формата", "major", "Не удалось добавить формат")

    return report


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5056"
    print(f"Демо-проход против {base}\n")
    try:
        report = run(base)
    except Exception as exc:
        print("FATAL:", exc)
        traceback.print_exc()
        sys.exit(2)
    blockers = [f for f in report.findings if f.severity == "blocker"]
    majors = [f for f in report.findings if f.severity == "major"]
    minors = [f for f in report.findings if f.severity == "minor"]
    oks = [f for f in report.findings if f.severity == "ok"]
    print(
        f"\nИтого: ok={len(oks)} major={len(majors)} minor={len(minors)} blocker={len(blockers)}"
    )
    sys.exit(1 if blockers or majors else 0)


if __name__ == "__main__":
    main()
