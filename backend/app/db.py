import os
import sqlite3
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("vivasayi.db")

# Default database path: /app/data/vivasayi.db for Docker, or local fallback
DEFAULT_DATA_DIR = Path(os.getenv("DATA_DIR", "/app/data" if os.path.exists("/app") else "./data"))
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "vivasayi.db"

DB_PATH = Path(os.getenv("DATABASE_PATH", str(DEFAULT_DB_PATH)))


def init_db():
    """Initialize the SQLite database schema and ensure data directory exists."""
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    speaker TEXT NOT NULL,
                    text TEXT NOT NULL,
                    language TEXT NOT NULL,
                    is_demo INTEGER NOT NULL DEFAULT 1
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.commit()
        logger.info(f"Database initialized successfully at {DB_PATH}")
    except Exception as e:
        logger.error(f"Failed to initialize database at {DB_PATH}: {e}")


def log_interaction(speaker: str, text: str, language: str = "en", is_demo: bool = True):
    """Persist a spoken interaction to the database volume."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO interactions (timestamp, speaker, text, language, is_demo)
                VALUES (?, ?, ?, ?, ?)
                """,
                (datetime.utcnow().isoformat(), speaker, text, language, 1 if is_demo else 0),
            )
            conn.commit()
    except Exception as e:
        logger.warning(f"Could not persist interaction: {e}")


def get_recent_interactions(limit: int = 20):
    """Retrieve recent interactions from persistent storage."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, timestamp, speaker, text, language, is_demo
                FROM interactions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cursor.fetchall()
            return [dict(r) for r in rows]
    except Exception as e:
        logger.warning(f"Could not fetch interactions: {e}")
        return []
