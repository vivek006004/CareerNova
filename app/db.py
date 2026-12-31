"""Database setup and seed loading.

Uses PostgreSQL when the DATABASE_URL environment variable is set.
Otherwise it uses a local SQLite file at data/careernova.db.
Change the SQLite file path with CN_DB_PATH.
"""
import json
import os
import sqlite3
from pathlib import Path

from . import security
from .seed_data import APTITUDE_QUESTIONS, INTERVIEW_QUESTIONS, JOBS, REAL_INTERVIEW_QUESTIONS, ROLES

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CN_DB_PATH") or BASE_DIR / "data" / "careernova.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

try:
    import psycopg
except ImportError:  # psycopg is only needed for PostgreSQL
    psycopg = None

# Errors the routes turn into "already registered".
IntegrityError = (sqlite3.IntegrityError,)
if psycopg is not None:
    IntegrityError = (sqlite3.IntegrityError, psycopg.errors.IntegrityError)

# Tables that have an auto number "id" column.
TABLES_WITH_ID = {
    "users", "resumes", "resume_analysis", "interview_results",
    "aptitude_results", "recommendations", "learning_progress", "saved_jobs", "applications",
    "answer_bank", "jobs",
}

# __PK__ and __TS__ differ between SQLite and PostgreSQL.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id __PK__,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',
    created_at __TS__
);
CREATE TABLE IF NOT EXISTS tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS password_resets (
    user_id INTEGER PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS oauth_states (
    state TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at __TS__
);
CREATE TABLE IF NOT EXISTS phone_codes (
    phone TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at __TS__
);
CREATE TABLE IF NOT EXISTS student_profile (
    user_id INTEGER PRIMARY KEY,
    education TEXT DEFAULT '',
    branch TEXT DEFAULT '',
    skills TEXT DEFAULT '{}',
    interests TEXT DEFAULT '',
    target_role TEXT DEFAULT '',
    updated_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS resumes (
    id __PK__,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS resume_analysis (
    id __PK__,
    user_id INTEGER NOT NULL,
    resume_id INTEGER,
    target_role TEXT NOT NULL,
    score REAL NOT NULL,
    found_skills TEXT NOT NULL,
    missing_skills TEXT NOT NULL,
    suggestions TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS interview_questions (
    id __PK__,
    role TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_keywords TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'practice'
);
CREATE TABLE IF NOT EXISTS interview_results (
    id __PK__,
    user_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    answer TEXT NOT NULL,
    score REAL NOT NULL,
    feedback TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS aptitude_questions (
    id __PK__,
    category TEXT NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL,
    answer_index INTEGER NOT NULL,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL DEFAULT 'easy',
    set_no INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS aptitude_results (
    id __PK__,
    user_id INTEGER NOT NULL,
    score INTEGER NOT NULL,
    total INTEGER NOT NULL,
    weak_topics TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS jobs (
    id __PK__,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL,
    experience_months INTEGER NOT NULL,
    description TEXT NOT NULL,
    skills TEXT NOT NULL,
    job_type TEXT NOT NULL DEFAULT 'Full-time',
    work_mode TEXT NOT NULL DEFAULT 'On-site',
    salary TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recommendations (
    id __PK__,
    user_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    score REAL NOT NULL,
    reason TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS saved_jobs (
    id __PK__,
    user_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    created_at __TS__,
    UNIQUE (user_id, job_id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS applications (
    id __PK__,
    user_id INTEGER NOT NULL,
    job_id INTEGER,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    job_url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Applied',
    notes TEXT NOT NULL DEFAULT '',
    created_at __TS__,
    updated_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS answer_bank (
    id __PK__,
    user_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    question TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL,
    score REAL NOT NULL DEFAULT 0,
    created_at __TS__,
    updated_at __TS__,
    UNIQUE (user_id, question_id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS learning_progress (
    id __PK__,
    user_id INTEGER NOT NULL,
    activity TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at __TS__,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
"""


def schema_sql(backend="sqlite"):
    """The table definitions for the chosen backend."""
    if backend == "postgres":
        pk = "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
        ts = "TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP"
    else:
        pk = "INTEGER PRIMARY KEY AUTOINCREMENT"
        ts = "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
    return SCHEMA.replace("__PK__", pk).replace("__TS__", ts)


def using_postgres():
    return DATABASE_URL.startswith(("postgres://", "postgresql://"))


# ---------- rows and cursors ----------

class Row:
    """A result row that you can read by number (row[0]) or by name (row["id"])."""

    def __init__(self, values, names):
        self._values = tuple(values)
        self._names = list(names)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._values[self._names.index(key)]

    def keys(self):
        return list(self._names)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __repr__(self):
        return f"Row({dict(zip(self._names, self._values))})"


class PostgresCursor:
    """Makes a psycopg cursor look like the SQLite one the routes expect."""

    def __init__(self, raw):
        self._raw = raw
        self.lastrowid = None

    def _wrap(self, row):
        if row is None:
            return None
        names = [column.name for column in self._raw.description or []]
        return Row(row, names)

    def fetchone(self):
        return self._wrap(self._raw.fetchone())

    def fetchall(self):
        return [self._wrap(row) for row in self._raw.fetchall()]


class PostgresConn:
    """Small adapter: SQLite style "?" placeholders and lastrowid on PostgreSQL."""

    backend = "postgres"

    def __init__(self):
        if psycopg is None:
            raise RuntimeError("psycopg is not installed. Run: python -m pip install 'psycopg[binary]'")
        self._conn = psycopg.connect(DATABASE_URL)

    def _run(self, sql, args=None):
        return self._conn.execute(sql.replace("?", "%s"), args or None)

    @staticmethod
    def _insert_table(sql):
        words = sql.strip().split()
        if len(words) < 3 or words[0].upper() != "INSERT":
            return None
        table = words[2].strip('"')
        if table.upper() == "INTO":
            table = words[3].strip('"')
        return table.lower()

    def execute(self, sql, args=()):
        text = sql.strip()
        table = self._insert_table(text)
        wants_id = table in TABLES_WITH_ID and "RETURNING" not in text.upper()
        if wants_id:
            text = text.rstrip().rstrip(";") + " RETURNING id"
        cursor = PostgresCursor(self._run(text, args))
        if wants_id:
            row = cursor._raw.fetchone()
            cursor.lastrowid = row[0] if row else None
        return cursor

    def executemany(self, sql, seq):
        with self._conn.cursor() as cur:
            cur.executemany(sql.replace("?", "%s"), seq)
        return cur

    def executescript(self, sql):
        self._run(sql)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()


# ---------- connection and setup ----------

def get_conn():
    if using_postgres():
        return PostgresConn()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI may close the connection on another thread.
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(schema_sql("postgres" if using_postgres() else "sqlite"))
        _seed(conn)
        _sync_aptitude(conn)
        _sync_interview(conn)
        _sync_jobs(conn)
        _ensure_admin(conn)


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _seed(conn):
    if _count(conn, "interview_questions") == 0:
        rows = []
        for role, questions in INTERVIEW_QUESTIONS.items():
            for question, keywords in questions:
                rows.append((role, question, keywords))
        conn.executemany(
            "INSERT INTO interview_questions (role, question, expected_keywords) VALUES (?, ?, ?)", rows
        )
    if _count(conn, "aptitude_questions") == 0:
        rows = [
            (category, question, json.dumps(options), answer, topic, difficulty, set_no)
            for category, question, options, answer, topic, difficulty, set_no in APTITUDE_QUESTIONS
        ]
        conn.executemany(
            "INSERT INTO aptitude_questions (category, question, options, answer_index, topic, difficulty, set_no) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    if _count(conn, "jobs") == 0:
        conn.executemany(
            "INSERT INTO jobs (title, company, location, experience_months, description, skills, "
            "job_type, work_mode, salary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(t, c, l, e, d, json.dumps(s), jt, wm, sal) for t, c, l, e, d, s, jt, wm, sal in JOBS],
        )


def _table_columns(conn, table):
    """Names of the columns in a table, for SQLite and PostgreSQL."""
    if getattr(conn, "backend", "sqlite") == "postgres":
        rows = conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", (table,)
        ).fetchall()
        return {row[0] for row in rows}
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _sync_jobs(conn):
    """Add job details and the new job listings to old and new databases."""
    columns = _table_columns(conn, "jobs")
    for name, definition in (
        ("job_type", "TEXT NOT NULL DEFAULT 'Full-time'"),
        ("work_mode", "TEXT NOT NULL DEFAULT 'On-site'"),
        ("salary", "TEXT NOT NULL DEFAULT ''"),
        ("source", "TEXT NOT NULL DEFAULT ''"),
        ("url", "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
    existing = {
        (row["title"], row["company"]): row["id"]
        for row in conn.execute("SELECT id, title, company FROM jobs").fetchall()
    }
    for title, company, location, exp, desc, skills, job_type, work_mode, salary in JOBS:
        key = (title, company)
        if key in existing:
            conn.execute(
                "UPDATE jobs SET location = ?, experience_months = ?, description = ?, skills = ?, "
                "job_type = ?, work_mode = ?, salary = ? WHERE id = ?",
                (location, exp, desc, json.dumps(skills), job_type, work_mode, salary, existing[key]),
            )
        else:
            conn.execute(
                "INSERT INTO jobs (title, company, location, experience_months, description, skills, "
                "job_type, work_mode, salary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (title, company, location, exp, desc, json.dumps(skills), job_type, work_mode, salary),
            )


def _sync_interview(conn):
    """Add the real interview question bank to old and new databases."""
    columns = _table_columns(conn, "interview_questions")
    if "kind" not in columns:
        conn.execute("ALTER TABLE interview_questions ADD COLUMN kind TEXT NOT NULL DEFAULT 'practice'")
    existing_real = {
        (row["role"], row["question"]): row["id"]
        for row in conn.execute(
            "SELECT id, role, question FROM interview_questions WHERE kind = 'real'"
        ).fetchall()
    }
    for role, questions in REAL_INTERVIEW_QUESTIONS.items():
        for question, keywords in questions:
            key = (role, question)
            if key in existing_real:
                conn.execute(
                    "UPDATE interview_questions SET expected_keywords = ? WHERE id = ?",
                    (keywords, existing_real[key]),
                )
            else:
                conn.execute(
                    "INSERT INTO interview_questions (role, question, expected_keywords, kind) "
                    "VALUES (?, ?, ?, 'real')", (role, question, keywords),
                )


def _sync_aptitude(conn):
    """Update the question bank on old and new databases."""
    columns = _table_columns(conn, "aptitude_questions")
    if "difficulty" not in columns:
        conn.execute("ALTER TABLE aptitude_questions ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'easy'")
    if "set_no" not in columns:
        conn.execute("ALTER TABLE aptitude_questions ADD COLUMN set_no INTEGER NOT NULL DEFAULT 1")
    existing = {
        (row["question"], row["options"]): row["id"]
        for row in conn.execute("SELECT id, question, options FROM aptitude_questions").fetchall()
    }
    for category, question, options, answer, topic, difficulty, set_no in APTITUDE_QUESTIONS:
        key = (question, json.dumps(options))
        if key in existing:
            conn.execute(
                "UPDATE aptitude_questions SET category=?, answer_index=?, topic=?, "
                "difficulty=?, set_no=? WHERE id=?",
                (category, answer, topic, difficulty, set_no, existing[key]),
            )
        else:
            conn.execute(
                "INSERT INTO aptitude_questions (category, question, options, answer_index, topic, difficulty, set_no) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (category, question, json.dumps(options), answer, topic, difficulty, set_no),
            )
    # Remove old questions that are no longer in the bank.
    texts = [item[1] for item in APTITUDE_QUESTIONS]
    marks = ",".join("?" for _ in texts)
    conn.execute(f"DELETE FROM aptitude_questions WHERE question NOT IN ({marks})", tuple(texts))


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
