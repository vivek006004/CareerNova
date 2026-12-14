"""SQLite database setup and seed loading."""
import json
import os
import sqlite3
from pathlib import Path

from . import security
from .seed_data import APTITUDE_QUESTIONS, INTERVIEW_QUESTIONS, JOBS, ROLES

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "careernova.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS student_profile (
    user_id INTEGER PRIMARY KEY,
    education TEXT DEFAULT '',
    branch TEXT DEFAULT '',
    skills TEXT DEFAULT '{}',
    interests TEXT DEFAULT '',
    target_role TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS resume_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    resume_id INTEGER,
    target_role TEXT NOT NULL,
    score REAL NOT NULL,
    found_skills TEXT NOT NULL,
    missing_skills TEXT NOT NULL,
    suggestions TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS interview_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_keywords TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interview_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    answer TEXT NOT NULL,
    score REAL NOT NULL,
    feedback TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS aptitude_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL,
    answer_index INTEGER NOT NULL,
    topic TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aptitude_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    score INTEGER NOT NULL,
    total INTEGER NOT NULL,
    weak_topics TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL,
    experience_months INTEGER NOT NULL,
    description TEXT NOT NULL,
    skills TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    score REAL NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS learning_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    activity TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
"""


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _seed(conn)
        _ensure_admin(conn)


def _seed(conn):
    if conn.execute("SELECT COUNT(*) FROM interview_questions").fetchone()[0] == 0:
        rows = []
        for role, questions in INTERVIEW_QUESTIONS.items():
            for question, keywords in questions:
                rows.append((role, question, keywords))
        conn.executemany(
            "INSERT INTO interview_questions (role, question, expected_keywords) VALUES (?, ?, ?)", rows
        )
    if conn.execute("SELECT COUNT(*) FROM aptitude_questions").fetchone()[0] == 0:
        rows = [
            (category, question, json.dumps(options), answer, topic)
            for category, question, options, answer, topic in APTITUDE_QUESTIONS
        ]
        conn.executemany(
            "INSERT INTO aptitude_questions (category, question, options, answer_index, topic) VALUES (?, ?, ?, ?, ?)",
            rows,
        )
    if conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO jobs (title, company, location, experience_months, description, skills) VALUES (?, ?, ?, ?, ?, ?)",
            [(t, c, l, e, d, json.dumps(s)) for t, c, l, e, d, s in JOBS],
        )


def _ensure_admin(conn):
    """Create the first admin account. Change the password with CN_ADMIN_PASSWORD."""
    if conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0] > 0:
        return
    email = os.environ.get("CN_ADMIN_EMAIL", "admin@careernova.ai").lower()
    password = os.environ.get("CN_ADMIN_PASSWORD", "admin123")
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        return
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
        ("CareerNova Admin", email, security.hash_password(password)),
    )
    print(f"[CareerNova] Admin account ready: {email}")


def role_names():
    return list(ROLES.keys())
