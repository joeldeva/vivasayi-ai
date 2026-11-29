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
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS financial_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    type TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    crop TEXT,
                    quantity TEXT,
                    notes TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS farm_activities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    activity TEXT NOT NULL,
                    crop TEXT,
                    details TEXT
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


def record_transaction(tx_type: str, amount: float, category: str, crop: str = None, quantity: str = None, notes: str = None) -> dict:
    """Record a financial transaction (expense or sale) into persistent storage."""
    try:
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO financial_transactions (timestamp, type, amount, category, crop, quantity, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (now, tx_type.lower(), float(amount), category, crop, quantity, notes),
            )
            tx_id = cursor.lastrowid
            conn.commit()
            return {
                "id": tx_id,
                "timestamp": now,
                "type": tx_type.lower(),
                "amount": float(amount),
                "category": category,
                "crop": crop,
                "quantity": quantity,
                "notes": notes,
                "status": "recorded",
            }
    except Exception as e:
        logger.error(f"Failed to record financial transaction: {e}")
        raise


def get_financial_summary(days: int = 30) -> dict:
    """Retrieve financial summary for the specified time range."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT type, SUM(amount) as total, COUNT(*) as count
                FROM financial_transactions
                GROUP BY type
                """
            )
            rows = cursor.fetchall()
            summary = {"total_sales": 0.0, "total_expenses": 0.0, "net_profit": 0.0, "transaction_count": 0, "recent_transactions": []}
            for row in rows:
                if row["type"] == "sale":
                    summary["total_sales"] = float(row["total"] or 0.0)
                elif row["type"] == "expense":
                    summary["total_expenses"] = float(row["total"] or 0.0)
                summary["transaction_count"] += int(row["count"] or 0)
            summary["net_profit"] = summary["total_sales"] - summary["total_expenses"]

            cursor.execute(
                """
                SELECT id, timestamp, type, amount, category, crop, quantity, notes
                FROM financial_transactions
                ORDER BY id DESC
                LIMIT 5
                """
            )
            summary["recent_transactions"] = [dict(r) for r in cursor.fetchall()]
            return summary
    except Exception as e:
        logger.warning(f"Failed to fetch financial summary: {e}")
        return {"total_sales": 0.0, "total_expenses": 0.0, "net_profit": 0.0, "transaction_count": 0, "recent_transactions": [], "error": str(e)}


def log_farm_activity(activity: str, crop: str = None, details: str = None) -> dict:
    """Log an agronomic farm activity (spraying, sowing, harvest, weeding)."""
    try:
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO farm_activities (timestamp, activity, crop, details)
                VALUES (?, ?, ?, ?)
                """,
                (now, activity, crop, details),
            )
            act_id = cursor.lastrowid
            conn.commit()
            return {
                "id": act_id,
                "timestamp": now,
                "activity": activity,
                "crop": crop,
                "details": details,
                "status": "logged",
            }
    except Exception as e:
        logger.error(f"Failed to log farm activity: {e}")
        raise


def get_recent_farm_activities(limit: int = 5) -> list:
    """Retrieve recent farm activities from persistent storage."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, timestamp, activity, crop, details
                FROM farm_activities
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.warning(f"Could not fetch farm activities: {e}")
        return []

