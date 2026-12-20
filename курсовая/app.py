"""Веб-сервис выбора формата йоги. Расчёт ELECTRE III живёт отдельно от страниц."""

from __future__ import annotations

import json
import secrets
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

import forms
import repository
import services
import unit_of_work
from domain import CRITERIA, EXPERIENCE, GOALS
from seed_data import write_sample_csv

APP_DIR = Path(__file__).resolve().parent
DEFAULT_DB = APP_DIR / "data" / "yoga.db"
SAMPLE_CSV = APP_DIR / "data" / "sample_formats.csv"


def create_app(db_path: str | Path | None = None, testing: bool = False) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(APP_DIR / "templates"),
        static_folder=str(APP_DIR / "static"),
    )
    path = Path(db_path) if db_path else DEFAULT_DB
    app.config["DB_PATH"] = str(path)
    app.config["SECRET_KEY"] = "yoga-electre-coursework"
    app.config["TESTING"] = testing
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000

    conn = repository.connect(path)
    repository.init_db(conn)
    services.wire()
    _refresh_stale_rankings(conn)
    conn.commit()
    conn.close()
    write_sample_csv(SAMPLE_CSV)

    @app.before_request
    def open_uow():
        if request.endpoint == "static":
            return
        g.uow = unit_of_work.UnitOfWork(repository.connect(app.config["DB_PATH"]))
        g.uow.__enter__()
        if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
            abort(400)

    @app.teardown_request
    def close_uow(exc):
        uow = g.pop("uow", None)
        if uow is None:
            return
        exc_type = None if exc is None else type(exc)
        uow.__exit__(exc_type, exc, None)

    @app.context_processor
    def inject():
        return {
            "csrf": csrf_token(),
            "criteria": CRITERIA,
            "goals": GOALS,
            "experience_levels": EXPERIENCE,
        }

    @app.template_filter("fmt")
    def fmt(value):
        number = float(value)
        if abs(number - round(number)) < 1e-9:
            return str(int(round(number)))
        return f"{number:.2f}".rstrip("0").rstrip(".")

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user_id = session.get("user_id")
            if user_id is None:
                return redirect(url_for("login", next=request.path))
            # Сессия могла остаться после смены/очистки БД (cookie на localhost без порта).
            if repository.get_user_by_id(unit_of_work.current().conn, int(user_id)) is None:
                session.clear()
                flash("Сессия устарела. Войдите снова.")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped

    @app.get("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("ranking"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            try:
                user_id = services.register_user(
                    request.form.get("email", ""), request.form.get("password", "")
                )
            except ValueError as exc:
                flash(str(exc))
                return render_template("register.html"), 400
            session["user_id"] = user_id
            session["email"] = forms.clean_email(request.form.get("email", ""))
            return redirect(url_for("ranking"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            try:
                user_id = services.authenticate(
                    request.form.get("email", ""), request.form.get("password", "")
                )
            except ValueError as exc:
                flash(str(exc))
                return render_template("login.html"), 400
            session["user_id"] = user_id
            session["email"] = forms.clean_email(request.form.get("email", ""))
            return redirect(_safe_next(request.form.get("next") or request.args.get("next")))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            try:
                chosen = forms.profile_from_form(request.form)
                services.update_profile(session["user_id"], chosen)
            except ValueError as exc:
                flash(str(exc))
                return render_template("profile.html", profile=_posted_profile_or_saved()), 400
            flash("Профиль сохранён. Подбор пересчитан.")
            return redirect(url_for("ranking"))
        try:
            chosen = repository.get_profile(unit_of_work.current().conn, session["user_id"])
        except LookupError:
            session.clear()
            flash("Профиль не найден. Войдите или зарегистрируйтесь снова.")
            return redirect(url_for("login"))
        return render_template("profile.html", profile=chosen)

    @app.get("/ranking")
    @login_required
    def ranking():
        try:
            filters = forms.filters_from_args(request.args)
            view = services.ranking_for(session["user_id"], filters)
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("ranking"))
        except LookupError as exc:
            flash(str(exc))
            return redirect(url_for("profile"))
        return render_template(
            "ranking.html",
            ranking=view,
            events=services.events_for(session["user_id"]),
        )

    @app.get("/format/<int:format_id>")
    @login_required
    def format_card(format_id: int):
        item = repository.get_format(unit_of_work.current().conn, format_id)
        if item is None:
            abort(404)
        try:
            filters = forms.filters_from_args(request.args)
            view = services.ranking_for(session["user_id"], filters)
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("ranking"))
        except LookupError as exc:
            flash(str(exc))
            return redirect(url_for("profile"))
        entry = view["entries"].get(str(format_id))
        profile = repository.get_profile(unit_of_work.current().conn, session["user_id"])
        return render_template(
            "format.html",
            item=item,
            entry=entry,
            scores=list(item.scores(profile.goal, profile.experience)),
            pairs=services.card_pairs(view, format_id) if entry else [],
        )

    @app.get("/compare")
    @login_required
    def compare():
        try:
            filters = forms.filters_from_args(request.args)
            view = services.ranking_for(session["user_id"], filters)
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("ranking"))
        except LookupError as exc:
            flash(str(exc))
            return redirect(url_for("profile"))
        chosen = []
        for raw in request.args.getlist("ids"):
            entry = view["entries"].get(str(raw))
            if entry is not None and entry not in chosen:
                chosen.append(entry)
        if len(chosen) < 2:
            flash("Отметьте хотя бы два формата в списке.")
            return redirect(url_for("ranking"))
        marks = []
        columns = list(zip(*(entry["values"] for entry in chosen)))
        for index, column in enumerate(columns):
            target = max(column) if CRITERIA[index].benefit else min(column)
            marks.append([abs(value - target) < 1e-9 for value in column])
        return render_template("compare.html", chosen=chosen, marks=marks)

    @app.get("/catalog")
    @login_required
    def catalog():
        return render_template(
            "catalog.html", formats=repository.list_formats(unit_of_work.current().conn)
        )

    @app.route("/catalog/new", methods=["GET", "POST"])
    @login_required
    def catalog_new():
        if request.method == "POST":
            try:
                services.save_new_format(forms.format_from_form(request.form))
            except ValueError as exc:
                flash(str(exc))
                return render_template("catalog_form.html", item=None, form=request.form), 400
            flash("Формат добавлен. Подборы пересчитаны.")
            return redirect(url_for("catalog"))
        return render_template("catalog_form.html", item=None, form={})

    @app.route("/catalog/<int:format_id>/edit", methods=["GET", "POST"])
    @login_required
    def catalog_edit(format_id: int):
        item = repository.get_format(unit_of_work.current().conn, format_id)
        if item is None:
            abort(404)
        if request.method == "POST":
            try:
                services.save_existing_format(forms.format_from_form(request.form, format_id))
            except ValueError as exc:
                flash(str(exc))
                return render_template("catalog_form.html", item=item, form=request.form), 400
            flash("Формат сохранён. Подборы пересчитаны.")
            return redirect(url_for("catalog"))
        return render_template("catalog_form.html", item=item, form={})

    @app.post("/catalog/<int:format_id>/publish")
    @login_required
    def catalog_publish(format_id: int):
        published = request.form.get("published") == "1"
        try:
            services.publish(format_id, published)
        except LookupError:
            abort(404)
        flash("Каталог обновлён. Подборы пересчитаны.")
        return redirect(url_for("catalog"))

    @app.post("/catalog/import")
    @login_required
    def catalog_import():
        upload = request.files.get("table")
        if upload is None or not upload.filename:
            flash("Выберите файл таблицы.")
            return redirect(url_for("catalog"))
        try:
            text = upload.read().decode("utf-8-sig")
            created, updated = services.import_csv(text)
        except (UnicodeDecodeError, ValueError) as exc:
            flash(str(exc) if isinstance(exc, ValueError) else "Нужен файл в кодировке UTF-8.")
            return redirect(url_for("catalog"))
        flash(f"Импорт готов: добавлено {created}, обновлено {updated}. Подборы пересчитаны.")
        return redirect(url_for("catalog"))

    @app.get("/catalog/sample.csv")
    @login_required
    def catalog_sample():
        write_sample_csv(SAMPLE_CSV)
        return send_file(SAMPLE_CSV, as_attachment=True, download_name="sample_formats.csv")

    @app.errorhandler(400)
    def bad_request(_exc):
        return render_template(
            "error.html", message="Форма устарела. Обновите страницу и отправьте ещё раз."
        ), 400

    @app.errorhandler(404)
    def missing(_exc):
        return render_template("error.html", message="Такой страницы здесь нет."), 404

    return app


def csrf_token() -> str:
    token = session.get("csrf")
    if not token:
        token = secrets.token_hex(16)
        session["csrf"] = token
    return token


def _safe_next(value: str | None) -> str:
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return url_for("ranking")


def _posted_profile_or_saved():
    try:
        return forms.profile_from_form(request.form)
    except ValueError:
        return repository.get_profile(unit_of_work.current().conn, session["user_id"])


def _refresh_stale_rankings(conn) -> None:
    """Стартовый пересчёт снимков старого формата (полный present) в dump_prepared."""
    rows = conn.execute("SELECT user_id, payload FROM rankings").fetchall()
    stale = []
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except json.JSONDecodeError:
            stale.append(int(row["user_id"]))
            continue
        if payload.get("version") != 1 or "kept_ids" not in payload:
            stale.append(int(row["user_id"]))
    if not stale:
        # Пользователи без снимка тоже получают расчёт при старте.
        for user_id in repository.list_user_ids(conn):
            if repository.get_ranking(conn, user_id) is None:
                services.store_ranking(conn, user_id)
        return
    for user_id in repository.list_user_ids(conn):
        services.store_ranking(conn, user_id)


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False)
