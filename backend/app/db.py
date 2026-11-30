import os
import json
import sqlite3
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any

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
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS weather_cache (
                    location_key TEXT PRIMARY KEY,
                    resolved_name TEXT NOT NULL,
                    resolved_name_ta TEXT NOT NULL,
                    district TEXT,
                    state TEXT,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    cached_at TEXT NOT NULL,
                    data_json TEXT NOT NULL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS market_cache (
                    query_key TEXT PRIMARY KEY,
                    commodity TEXT NOT NULL,
                    district TEXT,
                    market TEXT,
                    source_name TEXT NOT NULL,
                    cached_at TEXT NOT NULL,
                    records_json TEXT NOT NULL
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


def save_weather_cache(
    location_key: str,
    resolved_name: str,
    resolved_name_ta: str,
    district: str,
    state: str,
    latitude: float,
    longitude: float,
    data: dict,
    cached_at: Optional[str] = None,
) -> None:
    """Store timestamped weather forecast in SQLite cache."""
    try:
        now_iso = cached_at or datetime.now(timezone.utc).isoformat()
        data_str = json.dumps(data, ensure_ascii=False)
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO weather_cache
                (location_key, resolved_name, resolved_name_ta, district, state, latitude, longitude, cached_at, data_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    location_key.lower().strip(),
                    resolved_name,
                    resolved_name_ta,
                    district,
                    state,
                    float(latitude),
                    float(longitude),
                    now_iso,
                    data_str,
                ),
            )
            conn.commit()
    except Exception as e:
        logger.warning(f"Could not save weather cache for {location_key}: {e}")


def get_weather_cache(
    location_key: str,
    max_age_seconds: int = 1800,  # 30 minutes TTL
) -> Optional[Dict[str, Any]]:
    """
    Retrieve cached weather data from SQLite.
    Returns dict with parsed JSON, cached_at timestamp, age_seconds, and is_stale boolean.
    Distinguishes live/fresh cache from stale cache.
    """
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT location_key, resolved_name, resolved_name_ta, district, state, latitude, longitude, cached_at, data_json
                FROM weather_cache
                WHERE location_key = ?
                """,
                (location_key.lower().strip(),),
            )
            row = cursor.fetchone()
            if not row:
                return None

            cached_at_str = row["cached_at"]
            age_seconds, is_stale = _compute_cache_age(cached_at_str, max_age_seconds)
            data = json.loads(row["data_json"])

            return {
                "location_key": row["location_key"],
                "resolved_name": row["resolved_name"],
                "resolved_name_ta": row["resolved_name_ta"],
                "district": row["district"],
                "state": row["state"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "cached_at": cached_at_str,
                "age_seconds": int(age_seconds),
                "age_minutes": int(age_seconds // 60),
                "is_stale": is_stale,
                "data": data,
            }
    except Exception as e:
        logger.warning(f"Could not read weather cache for {location_key}: {e}")
        return None


def _compute_cache_age(cached_at_str: str, max_age_seconds: int) -> tuple:
    """Compute age in seconds and staleness flag from ISO timestamp."""
    try:
        cached_time = datetime.fromisoformat(cached_at_str)
        if cached_time.tzinfo is None:
            cached_time = cached_time.replace(tzinfo=timezone.utc)
        age_seconds = (datetime.now(timezone.utc) - cached_time).total_seconds()
    except Exception:
        age_seconds = 999999
    return age_seconds, age_seconds > max_age_seconds


def save_market_cache(
    query_key: str,
    commodity: str,
    district: Optional[str],
    market: Optional[str],
    source_name: str,
    records: list,
    cached_at: Optional[str] = None,
) -> None:
    """Store timestamped AGMARKNET / data.gov.in market records in SQLite cache."""
    try:
        now_iso = cached_at or datetime.now(timezone.utc).isoformat()
        records_str = json.dumps(records, ensure_ascii=False)
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO market_cache
                (query_key, commodity, district, market, source_name, cached_at, records_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    query_key.lower().strip(),
                    commodity,
                    district or "",
                    market or "",
                    source_name,
                    now_iso,
                    records_str,
                ),
            )
            conn.commit()
    except Exception as e:
        logger.warning(f"Could not save market cache for {query_key}: {e}")


def get_market_cache(
    query_key: str,
    max_age_seconds: int = 21600,  # 6 hours TTL for daily mandi prices
) -> Optional[Dict[str, Any]]:
    """Retrieve cached AGMARKNET market records from SQLite with staleness metadata."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT query_key, commodity, district, market, source_name, cached_at, records_json
                FROM market_cache
                WHERE query_key = ?
                """,
                (query_key.lower().strip(),),
            )
            row = cursor.fetchone()
            if not row:
                return None

            cached_at_str = row["cached_at"]
            age_seconds, is_stale = _compute_cache_age(cached_at_str, max_age_seconds)
            records = json.loads(row["records_json"])

            return {
                "query_key": row["query_key"],
                "commodity": row["commodity"],
                "district": row["district"],
                "market": row["market"],
                "source_name": row["source_name"],
                "cached_at": cached_at_str,
                "age_seconds": int(age_seconds),
                "age_minutes": int(age_seconds // 60),
                "is_stale": is_stale,
                "records": records,
            }
    except Exception as e:
        logger.warning(f"Could not read market cache for {query_key}: {e}")
        return None

