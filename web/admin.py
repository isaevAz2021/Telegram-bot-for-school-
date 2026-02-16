from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, flash

WEB_DIR = Path(__file__).resolve().parent
PROJECT_DIR = WEB_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))

from config import load_config
import db


def create_app() -> Flask:
    cfg = load_config()
    app = Flask(
        __name__,
        template_folder=str(WEB_DIR / "templates"),
        static_folder=str(WEB_DIR / "static"),
    )
    app.secret_key = cfg.flask_secret_key

    db.init_db()

    @app.get("/")
    def index():
        return redirect(url_for("teachers_page"))

    @app.get("/teachers")
    def teachers_page():
        teachers = db.list_teachers()
        teacher_subjects_map = {}
        for t in teachers:
            teacher_id = int(t["teacher_id"])
            subs = db.list_subjects_for_teacher(teacher_id)
            teacher_subjects_map[teacher_id] = [s["name"] for s in subs]
        return render_template("teachers.html", teachers=teachers, teacher_subjects_map=teacher_subjects_map)

    @app.post("/teachers/<int:teacher_id>/approve")
    def approve_teacher(teacher_id: int):
        db.approve_teacher(teacher_id)
        flash("Учитель подтверждён ✅", "success")
        return redirect(url_for("teachers_page"))

    @app.get("/subjects")
    def subjects_page():
        subjects = db.list_subjects()
        return render_template("subjects.html", subjects=subjects)

    @app.post("/subjects")
    def subjects_create():
        name = request.form.get("name", "").strip()
        if not name:
            flash("Название предмета не должно быть пустым.", "error")
            return redirect(url_for("subjects_page"))
        db.create_subject(name)
        flash("Предмет добавлен ✅", "success")
        return redirect(url_for("subjects_page"))

    @app.get("/teachers/<int:teacher_id>/assign")
    def assign_subjects_page(teacher_id: int):
        teacher = db.get_teacher_by_id(teacher_id)
        if not teacher:
            flash("Учитель не найден.", "error")
            return redirect(url_for("teachers_page"))

        subjects = db.list_subjects()
        assigned_ids = db.get_teacher_subject_ids(teacher_id)

        return render_template(
            "assign_subjects.html",
            teacher=teacher,
            subjects=subjects,
            assigned_ids=assigned_ids,
        )

    @app.post("/teachers/<int:teacher_id>/assign")
    def assign_subjects_save(teacher_id: int):
        subject_ids = request.form.getlist("subject_ids")
        ids = []
        for sid in subject_ids:
            try:
                ids.append(int(sid))
            except ValueError:
                pass
        db.set_teacher_subjects(teacher_id, ids)
        flash("Предметы назначены ✅", "success")
        return redirect(url_for("teachers_page"))

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=True)
