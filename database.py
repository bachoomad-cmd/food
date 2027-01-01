import sqlite3
from datetime import datetime, timezone
from config import DATABASE_PATH


def _connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                first_seen TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sent_meals (
                meal_date TEXT NOT NULL,
                meal_time TEXT NOT NULL,
                meal_title TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                PRIMARY KEY (meal_date, meal_time, meal_title)
            )
        """)


def register_user(telegram_id: int, first_name: str, last_name: str, username: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT telegram_id FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        conn.execute("""
            INSERT INTO users (telegram_id, first_name, last_name, username, first_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                first_name=excluded.first_name,
                last_name=excluded.last_name,
                username=excluded.username
        """, (
            telegram_id, first_name, last_name, username,
            datetime.now(timezone.utc).isoformat()
        ))
        return row is None


def add_message(telegram_id: int, role: str, content: str):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (telegram_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (telegram_id, role, content, datetime.now(timezone.utc).isoformat())
        )


def get_history(telegram_id: int, limit: int = 12):
    with _connect() as conn:
        rows = conn.execute("""
            SELECT role, content FROM messages
            WHERE telegram_id = ?
            ORDER BY id DESC LIMIT ?
        """, (telegram_id, limit)).fetchall()
    return [{"role": role, "content": content} for role, content in reversed(rows)]


def meal_was_sent(meal_date: str, meal_time: str, meal_title: str) -> bool:
    with _connect() as conn:
        row = conn.execute("""
            SELECT 1 FROM sent_meals
            WHERE meal_date=? AND meal_time=? AND meal_title=?
        """, (meal_date, meal_time, meal_title)).fetchone()
    return row is not None


def mark_meal_sent(meal_date: str, meal_time: str, meal_title: str):
    with _connect() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO sent_meals (meal_date, meal_time, meal_title, sent_at)
            VALUES (?, ?, ?, ?)
        """, (
            meal_date, meal_time, meal_title,
            datetime.now(timezone.utc).isoformat()
        ))
