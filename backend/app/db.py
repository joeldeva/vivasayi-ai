import os
import json
import uuid
import hashlib
import sqlite3
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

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
                    transaction_date TEXT NOT NULL DEFAULT '',
                    type TEXT NOT NULL,
                    item TEXT NOT NULL DEFAULT '',
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    crop TEXT,
                    quantity TEXT,
                    notes TEXT,
                    batch_id TEXT,
                    dedup_hash TEXT,
                    is_deleted INTEGER NOT NULL DEFAULT 0
                )
            """)
            # Safe schema migration for existing persistent volumes
            cursor.execute("PRAGMA table_info(financial_transactions)")
            existing_cols = {row[1] for row in cursor.fetchall()}
            migrations = {
                "transaction_date": "TEXT NOT NULL DEFAULT ''",
                "item": "TEXT NOT NULL DEFAULT ''",
                "batch_id": "TEXT",
                "dedup_hash": "TEXT",
                "is_deleted": "INTEGER NOT NULL DEFAULT 0",
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    cursor.execute(f"ALTER TABLE financial_transactions ADD COLUMN {col_name} {col_def}")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bookkeeping_undo_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    description TEXT NOT NULL,
                    target_ids_json TEXT NOT NULL,
                    previous_state_json TEXT,
                    undone INTEGER NOT NULL DEFAULT 0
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


def _compute_dedup_hash(
    tx_date: str,
    tx_type: str,
    item: str,
    amount: float,
    category: str,
    crop: Optional[str],
) -> str:
    """Compute deterministic fingerprint to prevent duplicate transaction entries."""
    raw = "|".join([
        (tx_date or "").strip().lower(),
        (tx_type or "expense").strip().lower(),
        (item or "").strip().lower(),
        f"{float(amount):.2f}",
        (category or "general").strip().lower(),
        (crop or "").strip().lower(),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def record_transaction(
    tx_type: str,
    amount: float,
    category: str,
    crop: str = None,
    quantity: str = None,
    notes: str = None,
    item: str = None,
    transaction_date: str = None,
    batch_id: str = None,
) -> dict:
    """Record a single financial transaction (expense or sale) into persistent storage."""
    try:
        now = datetime.utcnow().isoformat()
        tx_date = transaction_date or datetime.now().strftime("%Y-%m-%d")
        item_name = (item or category or "general").strip()
        dedup_hash = _compute_dedup_hash(tx_date, tx_type, item_name, float(amount), category, crop)

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO financial_transactions
                (timestamp, transaction_date, type, item, amount, category, crop, quantity, notes, batch_id, dedup_hash, is_deleted)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (now, tx_date, tx_type.lower(), item_name, float(amount), category, crop, quantity, notes, batch_id, dedup_hash),
            )
            tx_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO bookkeeping_undo_log (timestamp, action_type, description, target_ids_json, previous_state_json, undone)
                VALUES (?, 'batch_insert', ?, ?, NULL, 0)
                """,
                (now, f"Recorded {item_name} ₹{float(amount):,.0f}", json.dumps([tx_id])),
            )
            conn.commit()
            return {
                "id": tx_id,
                "timestamp": now,
                "transaction_date": tx_date,
                "type": tx_type.lower(),
                "item": item_name,
                "amount": float(amount),
                "category": category,
                "crop": crop,
                "quantity": quantity,
                "notes": notes,
                "batch_id": batch_id,
                "status": "recorded",
            }
    except Exception as e:
        logger.error(f"Failed to record financial transaction: {e}")
        raise


def record_expenses_batch(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Atomically save multiple confirmed expense entries in one SQLite transaction.
    Prevents duplicates against both existing active rows and within the batch itself.
    Computes exact batch totals in Python/SQLite.
    """
    if not entries:
        return {"inserted": [], "duplicates": [], "batch_id": None, "batch_total": 0.0}

    now = datetime.utcnow().isoformat()
    batch_id = str(uuid.uuid4())[:12]
    inserted: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []
    seen_hashes = set()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        for entry in entries:
            tx_date = entry.get("transaction_date") or datetime.now().strftime("%Y-%m-%d")
            tx_type = (entry.get("tx_type") or "expense").lower()
            item_name = (entry.get("item") or entry.get("category") or "general").strip()
            amount = round(float(entry["amount"]), 2)
            category = (entry.get("category") or "general").strip().lower()
            crop = entry.get("crop")
            quantity = entry.get("quantity")
            notes = entry.get("notes")

            d_hash = _compute_dedup_hash(tx_date, tx_type, item_name, amount, category, crop)

            # Duplicate check: within current batch OR already active in DB
            cursor.execute(
                "SELECT id FROM financial_transactions WHERE is_deleted = 0 AND dedup_hash = ? LIMIT 1",
                (d_hash,),
            )
            existing = cursor.fetchone()
            if d_hash in seen_hashes or existing is not None:
                duplicates.append({
                    "item": item_name,
                    "amount": amount,
                    "category": category,
                    "crop": crop,
                    "transaction_date": tx_date,
                    "existing_id": existing["id"] if existing else None,
                })
                continue

            seen_hashes.add(d_hash)
            cursor.execute(
                """
                INSERT INTO financial_transactions
                (timestamp, transaction_date, type, item, amount, category, crop, quantity, notes, batch_id, dedup_hash, is_deleted)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (now, tx_date, tx_type, item_name, amount, category, crop, quantity, notes, batch_id, d_hash),
            )
            tx_id = cursor.lastrowid
            inserted.append({
                "id": tx_id,
                "timestamp": now,
                "transaction_date": tx_date,
                "type": tx_type,
                "item": item_name,
                "amount": amount,
                "category": category,
                "crop": crop,
                "quantity": quantity,
                "notes": notes,
                "batch_id": batch_id,
            })

        if inserted:
            inserted_ids = [r["id"] for r in inserted]
            desc = ", ".join([f"{r['item']} ₹{int(r['amount'])}" for r in inserted[:3]])
            cursor.execute(
                """
                INSERT INTO bookkeeping_undo_log (timestamp, action_type, description, target_ids_json, previous_state_json, undone)
                VALUES (?, 'batch_insert', ?, ?, NULL, 0)
                """,
                (now, f"Added {len(inserted)} expense(s): {desc}", json.dumps(inserted_ids)),
            )

        conn.commit()
        batch_total = round(sum(r["amount"] for r in inserted), 2)
        return {
            "inserted": inserted,
            "duplicates": duplicates,
            "batch_id": batch_id,
            "batch_total": batch_total,
        }
    except Exception as e:
        conn.rollback()
        logger.error(f"Atomic batch expense write rolled back: {e}")
        raise
    finally:
        conn.close()


def _build_category_summary(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Compute exact category totals and percentage shares in backend Python code."""
    cat_map: Dict[str, Dict[str, Any]] = {}
    grand_total = sum(float(r.get("amount", 0.0)) for r in rows)
    for r in rows:
        cat = (r.get("category") or "general").lower()
        amt = float(r.get("amount", 0.0))
        if cat not in cat_map:
            cat_map[cat] = {"category": cat, "count": 0, "total": 0.0}
        cat_map[cat]["count"] += 1
        cat_map[cat]["total"] = round(cat_map[cat]["total"] + amt, 2)

    summary_list = []
    for info in cat_map.values():
        pct = round((info["total"] / grand_total) * 100.0, 1) if grand_total > 0 else 0.0
        summary_list.append({**info, "percentage": pct})

    summary_list.sort(key=lambda x: x["total"], reverse=True)
    return summary_list


def query_expenses(
    crop: Optional[str] = None,
    category: Optional[str] = None,
    item_query: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    tx_type: Optional[str] = "expense",
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Search and filter active financial entries with backend-computed totals and category breakdowns.
    """
    try:
        conditions = ["is_deleted = 0"]
        params: List[Any] = []

        if tx_type:
            conditions.append("LOWER(type) = ?")
            params.append(tx_type.lower())
        if crop:
            conditions.append("LOWER(crop) = ?")
            params.append(crop.lower().strip())
        if category:
            conditions.append("LOWER(category) = ?")
            params.append(category.lower().strip())
        if item_query:
            q = f"%{item_query.lower().strip()}%"
            conditions.append("(LOWER(item) LIKE ? OR LOWER(COALESCE(notes, '')) LIKE ? OR LOWER(category) LIKE ?)")
            params.extend([q, q, q])
        if date_from:
            conditions.append("COALESCE(NULLIF(transaction_date, ''), SUBSTR(timestamp, 1, 10)) >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("COALESCE(NULLIF(transaction_date, ''), SUBSTR(timestamp, 1, 10)) <= ?")
            params.append(date_to)

        where_sql = " AND ".join(conditions)

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT id, timestamp,
                       COALESCE(NULLIF(transaction_date, ''), SUBSTR(timestamp, 1, 10)) AS transaction_date,
                       type,
                       COALESCE(NULLIF(item, ''), category) AS item,
                       amount, category, crop, quantity, notes, batch_id
                FROM financial_transactions
                WHERE {where_sql}
                ORDER BY transaction_date DESC, id DESC
                LIMIT ?
                """,
                (*params, limit),
            )
            rows = [dict(r) for r in cursor.fetchall()]

            # Compute exact aggregate total across all matching records (not truncated by limit)
            cursor.execute(
                f"SELECT COALESCE(SUM(amount), 0.0) AS total, COUNT(*) AS cnt FROM financial_transactions WHERE {where_sql}",
                params,
            )
            agg = cursor.fetchone()
            total_amount = round(float(agg["total"] or 0.0), 2)
            total_count = int(agg["cnt"] or 0)

            return {
                "rows": rows,
                "total_amount": total_amount,
                "record_count": total_count,
                "category_summary": _build_category_summary(rows),
            }
    except Exception as e:
        logger.error(f"Failed to query expenses: {e}")
        return {"rows": [], "total_amount": 0.0, "record_count": 0, "category_summary": [], "error": str(e)}


def update_expense(
    expense_id: Optional[int] = None,
    item_match: Optional[str] = None,
    amount: Optional[float] = None,
    item: Optional[str] = None,
    category: Optional[str] = None,
    crop: Optional[str] = None,
    transaction_date: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update an active expense entry and record its previous snapshot in the undo log."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            target = None
            if expense_id is not None:
                cursor.execute("SELECT * FROM financial_transactions WHERE id = ? AND is_deleted = 0", (int(expense_id),))
                target = cursor.fetchone()
            elif item_match:
                q = f"%{item_match.lower().strip()}%"
                cursor.execute(
                    """
                    SELECT * FROM financial_transactions
                    WHERE is_deleted = 0 AND (LOWER(item) LIKE ? OR LOWER(category) LIKE ?)
                    ORDER BY id DESC LIMIT 1
                    """,
                    (q, q),
                )
                target = cursor.fetchone()
            else:
                cursor.execute(
                    "SELECT * FROM financial_transactions WHERE is_deleted = 0 AND type = 'expense' ORDER BY id DESC LIMIT 1"
                )
                target = cursor.fetchone()

            if not target:
                return None

            prev_dict = dict(target)
            new_amount = round(float(amount), 2) if amount is not None else float(prev_dict["amount"])
            new_item = item.strip() if item else (prev_dict.get("item") or prev_dict["category"])
            new_category = category.strip().lower() if category else prev_dict["category"]
            new_crop = crop.strip().lower() if crop else prev_dict.get("crop")
            new_date = transaction_date or prev_dict.get("transaction_date") or prev_dict["timestamp"][:10]
            new_hash = _compute_dedup_hash(new_date, prev_dict["type"], new_item, new_amount, new_category, new_crop)

            now = datetime.utcnow().isoformat()
            cursor.execute(
                """
                UPDATE financial_transactions
                SET amount = ?, item = ?, category = ?, crop = ?, transaction_date = ?, dedup_hash = ?
                WHERE id = ?
                """,
                (new_amount, new_item, new_category, new_crop, new_date, new_hash, prev_dict["id"]),
            )
            cursor.execute(
                """
                INSERT INTO bookkeeping_undo_log (timestamp, action_type, description, target_ids_json, previous_state_json, undone)
                VALUES (?, 'update', ?, ?, ?, 0)
                """,
                (
                    now,
                    f"Updated #{prev_dict['id']} ({new_item})",
                    json.dumps([prev_dict["id"]]),
                    json.dumps(prev_dict),
                ),
            )
            conn.commit()
            cursor.execute("SELECT * FROM financial_transactions WHERE id = ?", (prev_dict["id"],))
            updated = dict(cursor.fetchone())
            return {"updated": updated, "previous": prev_dict}
    except Exception as e:
        logger.error(f"Failed to update expense: {e}")
        raise


def soft_delete_expense(
    expense_id: Optional[int] = None,
    item_match: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Soft-delete an active expense entry and save undo log so deletion is reversible."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            target = None
            if expense_id is not None:
                cursor.execute("SELECT * FROM financial_transactions WHERE id = ? AND is_deleted = 0", (int(expense_id),))
                target = cursor.fetchone()
            elif item_match:
                q = f"%{item_match.lower().strip()}%"
                cursor.execute(
                    """
                    SELECT * FROM financial_transactions
                    WHERE is_deleted = 0 AND (LOWER(item) LIKE ? OR LOWER(category) LIKE ?)
                    ORDER BY id DESC LIMIT 1
                    """,
                    (q, q),
                )
                target = cursor.fetchone()
            else:
                cursor.execute(
                    "SELECT * FROM financial_transactions WHERE is_deleted = 0 AND type = 'expense' ORDER BY id DESC LIMIT 1"
                )
                target = cursor.fetchone()

            if not target:
                return None

            prev_dict = dict(target)
            now = datetime.utcnow().isoformat()
            cursor.execute("UPDATE financial_transactions SET is_deleted = 1 WHERE id = ?", (prev_dict["id"],))
            cursor.execute(
                """
                INSERT INTO bookkeeping_undo_log (timestamp, action_type, description, target_ids_json, previous_state_json, undone)
                VALUES (?, 'delete', ?, ?, ?, 0)
                """,
                (
                    now,
                    f"Deleted #{prev_dict['id']} ({prev_dict.get('item') or prev_dict['category']} ₹{int(prev_dict['amount'])})",
                    json.dumps([prev_dict["id"]]),
                    json.dumps(prev_dict),
                ),
            )
            conn.commit()
            return {"deleted": prev_dict}
    except Exception as e:
        logger.error(f"Failed to delete expense: {e}")
        raise


def undo_last_bookkeeping_action() -> Dict[str, Any]:
    """Revert the most recent non-undone bookkeeping mutation (batch_insert, update, or delete)."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM bookkeeping_undo_log WHERE undone = 0 ORDER BY id DESC LIMIT 1"
            )
            log_row = cursor.fetchone()
            if not log_row:
                return {"undone": False, "message": "No bookkeeping actions available to undo."}

            action_type = log_row["action_type"]
            target_ids = json.loads(log_row["target_ids_json"])
            prev_state = json.loads(log_row["previous_state_json"]) if log_row["previous_state_json"] else None

            if action_type == "batch_insert" and target_ids:
                placeholders = ",".join("?" for _ in target_ids)
                cursor.execute(f"UPDATE financial_transactions SET is_deleted = 1 WHERE id IN ({placeholders})", target_ids)
            elif action_type == "delete" and target_ids:
                placeholders = ",".join("?" for _ in target_ids)
                cursor.execute(f"UPDATE financial_transactions SET is_deleted = 0 WHERE id IN ({placeholders})", target_ids)
            elif action_type == "update" and prev_state:
                cursor.execute(
                    """
                    UPDATE financial_transactions
                    SET amount = ?, item = ?, category = ?, crop = ?, transaction_date = ?, dedup_hash = ?
                    WHERE id = ?
                    """,
                    (
                        prev_state["amount"],
                        prev_state.get("item") or prev_state["category"],
                        prev_state["category"],
                        prev_state.get("crop"),
                        prev_state.get("transaction_date") or prev_state["timestamp"][:10],
                        prev_state.get("dedup_hash"),
                        prev_state["id"],
                    ),
                )

            cursor.execute("UPDATE bookkeeping_undo_log SET undone = 1 WHERE id = ?", (log_row["id"],))
            conn.commit()
            return {
                "undone": True,
                "action_type": action_type,
                "description": log_row["description"],
                "affected_ids": target_ids,
            }
    except Exception as e:
        logger.error(f"Failed to undo bookkeeping action: {e}")
        raise


def get_financial_summary(days: int = 30) -> dict:
    """Retrieve financial summary and category breakdown for active records."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT type, SUM(amount) as total, COUNT(*) as count
                FROM financial_transactions
                WHERE is_deleted = 0
                GROUP BY type
                """
            )
            rows = cursor.fetchall()
            summary = {
                "total_sales": 0.0,
                "total_expenses": 0.0,
                "net_profit": 0.0,
                "transaction_count": 0,
                "recent_transactions": [],
                "category_summary": [],
            }
            for row in rows:
                if row["type"] == "sale":
                    summary["total_sales"] = float(row["total"] or 0.0)
                elif row["type"] == "expense":
                    summary["total_expenses"] = float(row["total"] or 0.0)
                summary["transaction_count"] += int(row["count"] or 0)
            summary["net_profit"] = round(summary["total_sales"] - summary["total_expenses"], 2)

            cursor.execute(
                """
                SELECT id, timestamp,
                       COALESCE(NULLIF(transaction_date, ''), SUBSTR(timestamp, 1, 10)) AS transaction_date,
                       type,
                       COALESCE(NULLIF(item, ''), category) AS item,
                       amount, category, crop, quantity, notes
                FROM financial_transactions
                WHERE is_deleted = 0
                ORDER BY transaction_date DESC, id DESC
                LIMIT 10
                """
            )
            recent = [dict(r) for r in cursor.fetchall()]
            summary["recent_transactions"] = recent

            cursor.execute(
                """
                SELECT category, amount
                FROM financial_transactions
                WHERE is_deleted = 0 AND type = 'expense'
                """
            )
            expense_rows = [dict(r) for r in cursor.fetchall()]
            summary["category_summary"] = _build_category_summary(expense_rows)
            return summary
    except Exception as e:
        logger.warning(f"Failed to fetch financial summary: {e}")
        return {"total_sales": 0.0, "total_expenses": 0.0, "net_profit": 0.0, "transaction_count": 0, "recent_transactions": [], "category_summary": [], "error": str(e)}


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

