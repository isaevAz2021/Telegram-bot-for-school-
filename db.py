from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "school.db"


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON;")
    con.execute("PRAGMA journal_mode = WAL;")
    con.execute("PRAGMA synchronous = NORMAL;")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _column_exists(con: sqlite3.Connection, table: str, col: str) -> bool:
    rows = con.execute(f"PRAGMA table_info({table});").fetchall()
    return any(r["name"] == col for r in rows)


def _ensure_column(con: sqlite3.Connection, table: str, col: str, col_def: str) -> None:
    if not _column_exists(con, table, col):
        con.execute(f'ALTER TABLE {table} ADD COLUMN "{col}" {col_def};')


def init_db() -> None:
    with connect() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id INTEGER NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('student', 'teacher')),
                "class" TEXT
            );

            CREATE TABLE IF NOT EXISTS teachers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                approved INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS teacher_subjects (
                teacher_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                PRIMARY KEY (teacher_id, subject_id),
                FOREIGN KEY(teacher_id) REFERENCES teachers(id) ON DELETE CASCADE,
                FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                UNIQUE(student_id, teacher_id),
                FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                chat_id INTEGER NOT NULL,
                sender_role TEXT NOT NULL CHECK(sender_role IN ('student', 'teacher')),
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(chat_id) REFERENCES chats(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS admin_chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS admin_messages (
                chat_id INTEGER NOT NULL,
                sender_role TEXT NOT NULL CHECK(sender_role IN ('user', 'admin')),
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(chat_id) REFERENCES admin_chats(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_users_tg_id ON users(tg_id);
            CREATE INDEX IF NOT EXISTS idx_teachers_approved ON teachers(approved);
            CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id);
            CREATE INDEX IF NOT EXISTS idx_admin_messages_chat_id ON admin_messages(chat_id);
            """
        )

        # миграции: новые поля в users
        _ensure_column(con, "users", "username", "TEXT")
        _ensure_column(con, "users", "phone", "TEXT")


# ---------- USERS ----------
def get_user_by_tg_id(tg_id: int):
    with connect() as con:
        return con.execute("SELECT * FROM users WHERE tg_id = ?;", (tg_id,)).fetchone()


def get_user_by_id(user_id: int):
    with connect() as con:
        return con.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()


def create_student(tg_id: int, full_name: str, class_name: str, username: str | None, phone: str) -> int:
    with connect() as con:
        cur = con.execute(
            'INSERT INTO users (tg_id, full_name, role, "class", username, phone) VALUES (?, ?, ?, ?, ?, ?);',
            (tg_id, full_name, "student", class_name, username, phone),
        )
        return int(cur.lastrowid)


def create_teacher_user(tg_id: int, full_name: str, username: str | None, phone: str) -> int:
    with connect() as con:
        cur = con.execute(
            'INSERT INTO users (tg_id, full_name, role, "class", username, phone) VALUES (?, ?, ?, NULL, ?, ?);',
            (tg_id, full_name, "teacher", username, phone),
        )
        user_id = int(cur.lastrowid)
        con.execute("INSERT INTO teachers (user_id, approved) VALUES (?, 0);", (user_id,))
        return user_id


def get_teacher_by_tg_id(tg_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT t.*, u.full_name, u.tg_id, u.username, u.phone
            FROM teachers t
            JOIN users u ON u.id = t.user_id
            WHERE u.tg_id = ?;
            """,
            (tg_id,),
        ).fetchone()


def get_teacher_by_id(teacher_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT t.*, u.full_name, u.tg_id, u.username, u.phone
            FROM teachers t
            JOIN users u ON u.id = t.user_id
            WHERE t.id = ?;
            """,
            (teacher_id,),
        ).fetchone()


def approve_teacher(teacher_id: int) -> None:
    with connect() as con:
        con.execute("UPDATE teachers SET approved = 1 WHERE id = ?;", (teacher_id,))


def list_teachers():
    with connect() as con:
        return con.execute(
            """
            SELECT t.id AS teacher_id, t.approved, u.full_name, u.tg_id, u.username, u.phone
            FROM teachers t
            JOIN users u ON u.id = t.user_id
            ORDER BY t.approved ASC, u.full_name ASC;
            """
        ).fetchall()


# ---------- SUBJECTS ----------
def list_subjects():
    with connect() as con:
        return con.execute("SELECT * FROM subjects ORDER BY name ASC;").fetchall()


def create_subject(name: str) -> None:
    name = name.strip()
    if not name:
        return
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?);", (name,))


def get_teacher_subject_ids(teacher_id: int) -> set[int]:
    with connect() as con:
        rows = con.execute(
            "SELECT subject_id FROM teacher_subjects WHERE teacher_id = ?;",
            (teacher_id,),
        ).fetchall()
        return {int(r["subject_id"]) for r in rows}


def set_teacher_subjects(teacher_id: int, subject_ids: Iterable[int]) -> None:
    ids = {int(x) for x in subject_ids}
    with connect() as con:
        con.execute("DELETE FROM teacher_subjects WHERE teacher_id = ?;", (teacher_id,))
        for sid in sorted(ids):
            con.execute(
                "INSERT INTO teacher_subjects (teacher_id, subject_id) VALUES (?, ?);",
                (teacher_id, sid),
            )


def list_subjects_for_teacher(teacher_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT s.*
            FROM subjects s
            JOIN teacher_subjects ts ON ts.subject_id = s.id
            WHERE ts.teacher_id = ?
            ORDER BY s.name ASC;
            """,
            (teacher_id,),
        ).fetchall()


def list_teachers_for_subject(subject_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT t.id AS teacher_id, u.full_name, u.tg_id
            FROM teachers t
            JOIN users u ON u.id = t.user_id
            JOIN teacher_subjects ts ON ts.teacher_id = t.id
            WHERE ts.subject_id = ?
              AND t.approved = 1
            ORDER BY u.full_name ASC;
            """,
            (subject_id,),
        ).fetchall()


# ---------- TEACHER CHAT ----------
def get_or_create_chat(student_user_id: int, teacher_id: int) -> int:
    with connect() as con:
        row = con.execute(
            "SELECT id FROM chats WHERE student_id = ? AND teacher_id = ?;",
            (student_user_id, teacher_id),
        ).fetchone()
        if row:
            return int(row["id"])
        cur = con.execute(
            "INSERT INTO chats (student_id, teacher_id) VALUES (?, ?);",
            (student_user_id, teacher_id),
        )
        return int(cur.lastrowid)


def get_chat(chat_id: int):
    with adminconnect() if False else connect() as con:  # keep syntax simple for linters
        return con.execute(
            """
            SELECT c.id AS chat_id,
                   c.student_id,
                   c.teacher_id,
                   su.tg_id AS student_tg_id,
                   su.full_name AS student_name,
                   su."class" AS student_class,
                   su.username AS student_username,
                   su.phone AS student_phone,
                   tu.tg_id AS teacher_tg_id,
                   tu.full_name AS teacher_name,
                   tu.username AS teacher_username,
                   tu.phone AS teacher_phone
            FROM chats c
            JOIN users su ON su.id = c.student_id
            JOIN teachers t ON t.id = c.teacher_id
            JOIN users tu ON tu.id = t.user_id
            WHERE c.id = ?;
            """,
            (chat_id,),
        ).fetchone()


def list_chats_for_student(student_user_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT c.id AS chat_id, tu.full_name AS teacher_name
            FROM chats c
            JOIN teachers t ON t.id = c.teacher_id
            JOIN users tu ON tu.id = t.user_id
            WHERE c.student_id = ?
            ORDER BY tu.full_name ASC;
            """,
            (student_user_id,),
        ).fetchall()


def list_chats_for_teacher(teacher_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT c.id AS chat_id, su.full_name AS student_name, su."class" AS student_class
            FROM chats c
            JOIN users su ON su.id = c.student_id
            WHERE c.teacher_id = ?
            ORDER BY su.full_name ASC;
            """,
            (teacher_id,),
        ).fetchall()


def add_message(chat_id: int, sender_role: str, text: str, timestamp_iso: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO messages (chat_id, sender_role, text, timestamp) VALUES (?, ?, ?, ?);",
            (chat_id, sender_role, text, timestamp_iso),
        )


# ---------- ADMIN CHAT ----------
def get_or_create_admin_chat(user_id: int) -> int:
    with connect() as con:
        row = con.execute("SELECT id FROM admin_chats WHERE user_id = ?;", (user_id,)).fetchone()
        if row:
            return int(row["id"])
        cur = con.execute("INSERT INTO admin_chats (user_id) VALUES (?);", (user_id,))
        return int(cur.lastrowid)


def get_admin_chat(chat_id: int):
    with connect() as con:
        return con.execute(
            """
            SELECT ac.id AS chat_id,
                   u.id AS user_id,
                   u.tg_id AS user_tg_id,
                   u.full_name AS user_full_name,
                   u."class" AS user_class,
                   u.username AS user_username,
                   u.phone AS user_phone
            FROM admin_chats ac
            JOIN users u ON u.id = ac.user_id
            WHERE ac.id = ?;
            """,
            (chat_id,),
        ).fetchone()


def add_admin_message(chat_id: int, sender_role: str, text: str, timestamp_iso: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO admin_messages (chat_id, sender_role, text, timestamp) VALUES (?, ?, ?, ?);",
            (chat_id, sender_role, text, timestamp_iso),
        )

