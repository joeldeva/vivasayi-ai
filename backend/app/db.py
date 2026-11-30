import os
import json
import uuid
import hashlib
import sqlite3
import logging
import re
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

logger = logging.getLogger("vivasayi.db")

# Default database path: /app/data/vivasayi.db for Docker, or local fallback
DEFAULT_DATA_DIR = Path(os.getenv("DATA_DIR", "/app/data" if os.path.exists("/app") else "./data"))
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "vivasayi.db"

DB_PATH = Path(os.getenv("DATABASE_PATH", str(DEFAULT_DB_PATH)))
_ACTIVE_DB_PATH: ContextVar[Optional[Path]] = ContextVar("vivasayi_active_db_path", default=None)
_SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def validate_session_id(session_id: Optional[str]) -> str:
    """Validate the opaque browser-session identifier used as a data boundary."""
    value = str(session_id or "").strip()
    if not _SESSION_ID_PATTERN.fullmatch(value):
        raise ValueError("A valid farmer session is required")
    return value


def get_db_path() -> Path:
    """Return the task-local farmer database, or the preserved legacy database."""
    return _ACTIVE_DB_PATH.get() or DB_PATH


def activate_session(session_id: Optional[str] = None) -> tuple[str, Token]:
    """Select an isolated SQLite file for one browser/voice session.

    Missing IDs are assigned a cryptographically random value for compatible
    non-browser clients. Browser clients persist their ID and reuse it for HTTP
    dashboard reads and the speech WebSocket.
    """
    resolved = validate_session_id(session_id) if session_id else uuid.uuid4().hex
    session_dir = DB_PATH.parent / "sessions"
    session_path = session_dir / f"{resolved}.db"
    return resolved, _ACTIVE_DB_PATH.set(session_path)


def reset_session(token: Token) -> None:
    _ACTIVE_DB_PATH.reset(token)


@contextmanager
def session_scope(session_id: str):
    """Activate and initialize an isolated farmer database for one HTTP request."""
    resolved, token = activate_session(validate_session_id(session_id))
    try:
        init_db()
        yield resolved
    finally:
        reset_session(token)


def init_db():
    """Initialize the SQLite database schema and ensure data directory exists."""
    db_path = get_db_path()
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path, timeout=15.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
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
                    is_deleted INTEGER NOT NULL DEFAULT 0,
                    ledger_scope TEXT NOT NULL DEFAULT 'farm'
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
                "ledger_scope": "TEXT NOT NULL DEFAULT 'farm'",
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    cursor.execute(f"ALTER TABLE financial_transactions ADD COLUMN {col_name} {col_def}")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sales_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    sale_date TEXT NOT NULL,
                    crop TEXT NOT NULL,
                    quantity_value REAL NOT NULL,
                    quantity_unit TEXT NOT NULL,
                    quantity_display TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    total_amount REAL NOT NULL,
                    received_amount REAL NOT NULL DEFAULT 0.0,
                    outstanding_balance REAL NOT NULL DEFAULT 0.0,
                    payment_status TEXT NOT NULL DEFAULT 'paid',
                    buyer TEXT NOT NULL DEFAULT 'General Buyer',
                    ledger_scope TEXT NOT NULL DEFAULT 'farm',
                    notes TEXT,
                    dedup_hash TEXT,
                    is_deleted INTEGER NOT NULL DEFAULT 0
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sale_payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    payment_date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    notes TEXT
                )
            """)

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
                    plot_name TEXT,
                    details TEXT
                )
            """)
            cursor.execute("PRAGMA table_info(farm_activities)")
            act_cols = {row[1] for row in cursor.fetchall()}
            if "plot_name" not in act_cols:
                cursor.execute("ALTER TABLE farm_activities ADD COLUMN plot_name TEXT")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS farmer_profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    farmer_name TEXT,
                    preferred_language TEXT,
                    location_name TEXT,
                    district TEXT,
                    seasonal_budget REAL,
                    preferences_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS farm_plots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plot_name TEXT NOT NULL,
                    crop TEXT,
                    acreage REAL,
                    sowing_date TEXT,
                    soil_type TEXT,
                    irrigation_type TEXT,
                    budget REAL,
                    notes TEXT,
                    is_deleted INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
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
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")


def log_interaction(speaker: str, text: str, language: str = "en", is_demo: bool = False):
    """Persist a spoken interaction to the database volume."""
    try:
        with sqlite3.connect(get_db_path(), timeout=15.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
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
        with sqlite3.connect(get_db_path()) as conn:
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
    ledger_scope: str = "farm",
) -> dict:
    """Record a single financial transaction (expense or sale) into persistent storage."""
    try:
        now = datetime.utcnow().isoformat()
        tx_date = transaction_date or datetime.now().strftime("%Y-%m-%d")
        item_name = (item or category or "general").strip()
        scope = (ledger_scope or "farm").lower()
        dedup_hash = _compute_dedup_hash(tx_date, f"{scope}:{tx_type}", item_name, float(amount), category, crop)

        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO financial_transactions
                (timestamp, transaction_date, type, item, amount, category, crop, quantity, notes, batch_id, dedup_hash, is_deleted, ledger_scope)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (now, tx_date, tx_type.lower(), item_name, float(amount), category, crop, quantity, notes, batch_id, dedup_hash, scope),
            )
            tx_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO bookkeeping_undo_log (timestamp, action_type, description, target_ids_json, previous_state_json, undone)
                VALUES (?, 'batch_insert', ?, ?, NULL, 0)
                """,
                (now, f"Recorded ({scope}) {item_name} ₹{float(amount):,.0f}", json.dumps([tx_id])),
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
                "ledger_scope": scope,
                "status": "recorded",
            }
    except Exception as e:
        logger.error(f"Failed to record financial transaction: {e}")
        raise


def record_expenses_batch(entries: List[Dict[str, Any]], ledger_scope: str = "farm") -> Dict[str, Any]:
    """
    Atomically save multiple confirmed expense entries in one SQLite transaction.
    Prevents duplicates against both existing active rows and within the batch itself.
    Computes exact batch totals in Python/SQLite. Keeps farm and household scopes strictly separate.
    """
    if not entries:
        return {"inserted": [], "duplicates": [], "batch_id": None, "batch_total": 0.0}

    now = datetime.utcnow().isoformat()
    batch_id = str(uuid.uuid4())[:12]
    inserted: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []
    seen_hashes = set()

    conn = sqlite3.connect(get_db_path())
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
            scope = (entry.get("ledger_scope") or ledger_scope or "farm").lower()

            d_hash = _compute_dedup_hash(tx_date, f"{scope}:{tx_type}", item_name, amount, category, crop)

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
                    "ledger_scope": scope,
                    "existing_id": existing["id"] if existing else None,
                })
                continue

            seen_hashes.add(d_hash)
            cursor.execute(
                """
                INSERT INTO financial_transactions
                (timestamp, transaction_date, type, item, amount, category, crop, quantity, notes, batch_id, dedup_hash, is_deleted, ledger_scope)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (now, tx_date, tx_type, item_name, amount, category, crop, quantity, notes, batch_id, d_hash, scope),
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
                "ledger_scope": scope,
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
    ledger_scope: str = "farm",
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Search and filter active financial entries within an isolated ledger_scope ('farm' vs 'household')
    with backend-computed totals and category breakdowns.
    """
    try:
        conditions = ["is_deleted = 0", "COALESCE(NULLIF(ledger_scope, ''), 'farm') = ?"]
        params: List[Any] = [(ledger_scope or "farm").lower()]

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

        with sqlite3.connect(get_db_path()) as conn:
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
        with sqlite3.connect(get_db_path()) as conn:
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
        with sqlite3.connect(get_db_path()) as conn:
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
        with sqlite3.connect(get_db_path()) as conn:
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


def get_financial_summary(days: int = 30, ledger_scope: str = "farm") -> dict:
    """
    Retrieve financial summary and category breakdown for active records in the specified ledger_scope.
    Farm finances and household finances are strictly isolated.
    """
    try:
        scope = (ledger_scope or "farm").lower()
        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT type, SUM(amount) as total, COUNT(*) as count
                FROM financial_transactions
                WHERE is_deleted = 0 AND COALESCE(NULLIF(ledger_scope, ''), 'farm') = ?
                GROUP BY type
                """,
                (scope,),
            )
            rows = cursor.fetchall()
            summary = {
                "ledger_scope": scope,
                "total_sales": 0.0,
                "total_received": 0.0,
                "total_outstanding": 0.0,
                "total_expenses": 0.0,
                "net_profit": 0.0,
                "transaction_count": 0,
                "recent_transactions": [],
                "category_summary": [],
            }
            for row in rows:
                if row["type"] == "sale":
                    summary["total_sales"] = float(row["total"] or 0.0)
                    summary["total_received"] += float(row["total"] or 0.0)
                elif row["type"] == "expense":
                    summary["total_expenses"] = float(row["total"] or 0.0)
                summary["transaction_count"] += int(row["count"] or 0)

            # Add detailed farm sales from sales_records when summarizing farm scope
            if scope == "farm":
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(total_amount), 0.0) AS rev,
                           COALESCE(SUM(received_amount), 0.0) AS rec,
                           COALESCE(SUM(outstanding_balance), 0.0) AS bal,
                           COUNT(*) AS cnt
                    FROM sales_records
                    WHERE is_deleted = 0 AND ledger_scope = 'farm'
                    """
                )
                s_agg = cursor.fetchone()
                if s_agg:
                    summary["total_sales"] = round(summary["total_sales"] + float(s_agg["rev"] or 0.0), 2)
                    summary["total_received"] = round(summary["total_received"] + float(s_agg["rec"] or 0.0), 2)
                    summary["total_outstanding"] = round(float(s_agg["bal"] or 0.0), 2)
                    summary["transaction_count"] += int(s_agg["cnt"] or 0)

            summary["net_profit"] = round(summary["total_sales"] - summary["total_expenses"], 2)

            cursor.execute(
                """
                SELECT id, timestamp,
                       COALESCE(NULLIF(transaction_date, ''), SUBSTR(timestamp, 1, 10)) AS transaction_date,
                       type,
                       COALESCE(NULLIF(item, ''), category) AS item,
                       amount, category, crop, quantity, notes,
                       COALESCE(NULLIF(ledger_scope, ''), 'farm') AS ledger_scope
                FROM financial_transactions
                WHERE is_deleted = 0 AND COALESCE(NULLIF(ledger_scope, ''), 'farm') = ?
                ORDER BY transaction_date DESC, id DESC
                LIMIT 10
                """,
                (scope,),
            )
            recent = [dict(r) for r in cursor.fetchall()]
            summary["recent_transactions"] = recent

            cursor.execute(
                """
                SELECT category, amount
                FROM financial_transactions
                WHERE is_deleted = 0 AND type = 'expense' AND COALESCE(NULLIF(ledger_scope, ''), 'farm') = ?
                """,
                (scope,),
            )
            expense_rows = [dict(r) for r in cursor.fetchall()]
            summary["category_summary"] = _build_category_summary(expense_rows)
            return summary
    except Exception as e:
        logger.warning(f"Failed to fetch financial summary: {e}")
        return {"ledger_scope": ledger_scope, "total_sales": 0.0, "total_received": 0.0, "total_outstanding": 0.0, "total_expenses": 0.0, "net_profit": 0.0, "transaction_count": 0, "recent_transactions": [], "category_summary": [], "error": str(e)}


# ==============================================================================
# Voice-Controlled Farm Sales & Revenue Tracking (Separate from Household Ledger)
# ==============================================================================

def _compute_sale_status(total_amount: float, received_amount: float) -> tuple:
    """Deterministically compute outstanding balance and payment status."""
    total = round(float(total_amount), 2)
    received = round(max(0.0, float(received_amount)), 2)
    if received > total:
        received = total
    balance = round(max(0.0, total - received), 2)
    if balance == 0.0 and total > 0.0:
        status = "paid"
    elif received == 0.0:
        status = "unpaid"
    else:
        status = "partial"
    return received, balance, status


def record_sale(
    crop: str,
    quantity_value: float,
    quantity_unit: str,
    unit_price: float,
    total_amount: Optional[float] = None,
    received_amount: float = 0.0,
    buyer: str = "General Buyer",
    sale_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Record a farm crop sale deterministically in SQLite with duplicate prevention
    and initial payment logging. Always isolated to ledger_scope='farm'.
    """
    now = datetime.utcnow().isoformat()
    s_date = sale_date or datetime.now().strftime("%Y-%m-%d")
    q_val = round(float(quantity_value or 1.0), 2)
    u_price = round(float(unit_price or 0.0), 2)

    if u_price > 0 and q_val > 0:
        calc_total = round(q_val * u_price, 2)
    elif total_amount is not None:
        calc_total = round(float(total_amount), 2)
        if q_val > 0:
            u_price = round(calc_total / q_val, 2)
    else:
        raise ValueError("Cannot compute sale total without unit_price or total_amount")

    rec_amt, bal_amt, pay_status = _compute_sale_status(calc_total, received_amount)
    q_disp = f"{int(q_val) if q_val == int(q_val) else q_val} {quantity_unit}".strip()
    buyer_clean = (buyer or "General Buyer").strip()
    crop_clean = crop.strip().lower()

    dedup_raw = f"sale|{s_date}|{crop_clean}|{q_val:.2f}|{u_price:.2f}|{calc_total:.2f}|{buyer_clean.lower()}"
    dedup_hash = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()[:24]

    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM sales_records WHERE is_deleted = 0 AND dedup_hash = ? LIMIT 1",
            (dedup_hash,),
        )
        existing = cursor.fetchone()
        if existing:
            conn.commit()
            return {"duplicate": True, "sale": dict(existing)}

        cursor.execute(
            """
            INSERT INTO sales_records
            (timestamp, sale_date, crop, quantity_value, quantity_unit, quantity_display,
             unit_price, total_amount, received_amount, outstanding_balance, payment_status,
             buyer, ledger_scope, notes, dedup_hash, is_deleted)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'farm', ?, ?, 0)
            """,
            (now, s_date, crop_clean, q_val, quantity_unit, q_disp, u_price, calc_total, rec_amt, bal_amt, pay_status, buyer_clean, notes, dedup_hash),
        )
        sale_id = cursor.lastrowid
        if rec_amt > 0:
            cursor.execute(
                """
                INSERT INTO sale_payments (sale_id, timestamp, payment_date, amount, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sale_id, now, s_date, rec_amt, "Initial payment upon sale"),
            )
        conn.commit()
        cursor.execute("SELECT * FROM sales_records WHERE id = ?", (sale_id,))
        return {"duplicate": False, "sale": dict(cursor.fetchone())}
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to record sale: {e}")
        raise
    finally:
        conn.close()


def record_sale_payment(
    payment_amount: float,
    sale_id: Optional[int] = None,
    buyer: Optional[str] = None,
    crop: Optional[str] = None,
    payment_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Apply a partial or full payment to an open sale record atomically."""
    now = datetime.utcnow().isoformat()
    p_date = payment_date or datetime.now().strftime("%Y-%m-%d")
    pay_amt = round(float(payment_amount), 2)

    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        target = None
        if sale_id is not None:
            cursor.execute("SELECT * FROM sales_records WHERE id = ? AND is_deleted = 0", (int(sale_id),))
            target = cursor.fetchone()
        else:
            conds = ["is_deleted = 0", "outstanding_balance > 0"]
            params: List[Any] = []
            if buyer:
                conds.append("LOWER(buyer) LIKE ?")
                params.append(f"%{buyer.lower().strip()}%")
            if crop:
                conds.append("LOWER(crop) = ?")
                params.append(crop.lower().strip())
            sql = f"SELECT * FROM sales_records WHERE {' AND '.join(conds)} ORDER BY sale_date DESC, id DESC LIMIT 1"
            cursor.execute(sql, params)
            target = cursor.fetchone()

        if not target:
            conn.commit()
            return None

        prev = dict(target)
        new_received, new_balance, new_status = _compute_sale_status(
            prev["total_amount"], prev["received_amount"] + pay_amt
        )
        applied_amt = round(new_received - prev["received_amount"], 2)

        cursor.execute(
            """
            UPDATE sales_records
            SET received_amount = ?, outstanding_balance = ?, payment_status = ?
            WHERE id = ?
            """,
            (new_received, new_balance, new_status, prev["id"]),
        )
        cursor.execute(
            """
            INSERT INTO sale_payments (sale_id, timestamp, payment_date, amount, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (prev["id"], now, p_date, applied_amt, notes or f"Payment from {prev['buyer']}"),
        )
        conn.commit()
        cursor.execute("SELECT * FROM sales_records WHERE id = ?", (prev["id"],))
        return {
            "sale": dict(cursor.fetchone()),
            "previous": prev,
            "applied_payment": applied_amt,
            "payment_date": p_date,
        }
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to record sale payment: {e}")
        raise
    finally:
        conn.close()


def update_sale(
    sale_id: Optional[int] = None,
    buyer_match: Optional[str] = None,
    crop_match: Optional[str] = None,
    quantity_value: Optional[float] = None,
    unit_price: Optional[float] = None,
    total_amount: Optional[float] = None,
    received_amount: Optional[float] = None,
    buyer: Optional[str] = None,
    sale_date: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update a sale record and recalculate totals, balance, and payment status deterministically."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        target = None
        if sale_id is not None:
            cursor.execute("SELECT * FROM sales_records WHERE id = ? AND is_deleted = 0", (int(sale_id),))
            target = cursor.fetchone()
        else:
            conds = ["is_deleted = 0"]
            params: List[Any] = []
            if buyer_match:
                conds.append("LOWER(buyer) LIKE ?")
                params.append(f"%{buyer_match.lower().strip()}%")
            if crop_match:
                conds.append("LOWER(crop) = ?")
                params.append(crop_match.lower().strip())
            sql = f"SELECT * FROM sales_records WHERE {' AND '.join(conds)} ORDER BY id DESC LIMIT 1"
            cursor.execute(sql, params)
            target = cursor.fetchone()

        if not target:
            conn.commit()
            return None

        prev = dict(target)
        new_qty = round(float(quantity_value), 2) if quantity_value is not None else float(prev["quantity_value"])
        new_up = round(float(unit_price), 2) if unit_price is not None else float(prev["unit_price"])

        if total_amount is not None and unit_price is None and quantity_value is None:
            new_total = round(float(total_amount), 2)
            if new_qty > 0:
                new_up = round(new_total / new_qty, 2)
        else:
            new_total = round(new_qty * new_up, 2) if new_up > 0 else float(prev["total_amount"])

        new_rec_input = float(received_amount) if received_amount is not None else float(prev["received_amount"])
        new_rec, new_bal, new_status = _compute_sale_status(new_total, new_rec_input)
        new_buyer = buyer.strip() if buyer else prev["buyer"]
        new_date = sale_date or prev["sale_date"]
        q_disp = f"{int(new_qty) if new_qty == int(new_qty) else new_qty} {prev['quantity_unit']}".strip()

        cursor.execute(
            """
            UPDATE sales_records
            SET quantity_value = ?, quantity_display = ?, unit_price = ?, total_amount = ?,
                received_amount = ?, outstanding_balance = ?, payment_status = ?,
                buyer = ?, sale_date = ?
            WHERE id = ?
            """,
            (new_qty, q_disp, new_up, new_total, new_rec, new_bal, new_status, new_buyer, new_date, prev["id"]),
        )
        conn.commit()
        cursor.execute("SELECT * FROM sales_records WHERE id = ?", (prev["id"],))
        return {"updated": dict(cursor.fetchone()), "previous": prev}
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to update sale record: {e}")
        raise
    finally:
        conn.close()


def query_sales_revenue(
    crop: Optional[str] = None,
    buyer: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    payment_status_filter: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Query farm sales history and compute deterministic revenue & payment summaries.
    Supports unpaid/partial filtering, buyer search, crop filtering, and date ranges.
    """
    try:
        conditions = ["is_deleted = 0", "ledger_scope = 'farm'"]
        params: List[Any] = []

        if crop:
            conditions.append("LOWER(crop) = ?")
            params.append(crop.lower().strip())
        if buyer:
            conditions.append("LOWER(buyer) LIKE ?")
            params.append(f"%{buyer.lower().strip()}%")
        if date_from:
            conditions.append("sale_date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("sale_date <= ?")
            params.append(date_to)
        if payment_status_filter == "unpaid_or_partial":
            conditions.append("outstanding_balance > 0")
        elif payment_status_filter in ("paid", "partial", "unpaid"):
            conditions.append("payment_status = ?")
            params.append(payment_status_filter)

        where_sql = " AND ".join(conditions)

        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT * FROM sales_records
                WHERE {where_sql}
                ORDER BY sale_date DESC, id DESC
                LIMIT ?
                """,
                (*params, limit),
            )
            rows = [dict(r) for r in cursor.fetchall()]

            cursor.execute(
                f"""
                SELECT
                    COALESCE(SUM(total_amount), 0.0) AS total_revenue,
                    COALESCE(SUM(received_amount), 0.0) AS total_received,
                    COALESCE(SUM(outstanding_balance), 0.0) AS total_outstanding,
                    COUNT(*) AS sale_count,
                    SUM(CASE WHEN payment_status = 'paid' THEN 1 ELSE 0 END) AS paid_count,
                    SUM(CASE WHEN payment_status = 'partial' THEN 1 ELSE 0 END) AS partial_count,
                    SUM(CASE WHEN payment_status = 'unpaid' THEN 1 ELSE 0 END) AS unpaid_count
                FROM sales_records
                WHERE {where_sql}
                """,
                params,
            )
            agg = dict(cursor.fetchone())
            rev = round(float(agg["total_revenue"] or 0.0), 2)
            rec = round(float(agg["total_received"] or 0.0), 2)
            out = round(float(agg["total_outstanding"] or 0.0), 2)
            coll_pct = round((rec / rev) * 100.0, 1) if rev > 0 else 0.0

            return {
                "rows": rows,
                "payment_summary": {
                    "total_revenue": rev,
                    "total_received": rec,
                    "total_outstanding": out,
                    "sale_count": int(agg["sale_count"] or 0),
                    "paid_count": int(agg["paid_count"] or 0),
                    "partial_count": int(agg["partial_count"] or 0),
                    "unpaid_count": int(agg["unpaid_count"] or 0),
                    "collection_rate_pct": coll_pct,
                },
            }
    except Exception as e:
        logger.error(f"Failed to query sales revenue: {e}")
        return {
            "rows": [],
            "payment_summary": {
                "total_revenue": 0.0,
                "total_received": 0.0,
                "total_outstanding": 0.0,
                "sale_count": 0,
                "paid_count": 0,
                "partial_count": 0,
                "unpaid_count": 0,
                "collection_rate_pct": 0.0,
            },
            "error": str(e),
        }


def log_farm_activity(activity: str, crop: str = None, details: str = None) -> dict:
    """Log an agronomic farm activity (spraying, sowing, harvest, weeding)."""
    try:
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(get_db_path(), timeout=15.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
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
        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, timestamp, activity, crop, plot_name, details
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


# ==============================================================================
# Persistent Farm Memory (Farmer Profile, Plots, Preferences & History)
# ==============================================================================

def get_farmer_profile() -> Dict[str, Any]:
    """
    Retrieve saved farmer profile and preferences.
    Returns None for unset fields — NEVER invents missing profile information.
    """
    empty_profile = {
        "farmer_name": None,
        "preferred_language": None,
        "location_name": None,
        "district": None,
        "seasonal_budget": None,
        "preferences": {},
        "updated_at": None,
        "is_configured": False,
    }
    try:
        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM farmer_profile WHERE id = 1")
            row = cursor.fetchone()
            if not row:
                return empty_profile
            prefs = {}
            try:
                prefs = json.loads(row["preferences_json"] or "{}")
            except Exception:
                prefs = {}
            has_any = any([
                row["farmer_name"],
                row["preferred_language"],
                row["location_name"],
                row["district"],
                row["seasonal_budget"] is not None,
                bool(prefs),
            ])
            return {
                "farmer_name": row["farmer_name"],
                "preferred_language": row["preferred_language"],
                "location_name": row["location_name"],
                "district": row["district"],
                "seasonal_budget": float(row["seasonal_budget"]) if row["seasonal_budget"] is not None else None,
                "preferences": prefs,
                "updated_at": row["updated_at"],
                "is_configured": has_any,
            }
    except Exception as e:
        logger.warning(f"Could not fetch farmer profile: {e}")
        return empty_profile


def upsert_farmer_profile(
    farmer_name: Optional[str] = None,
    preferred_language: Optional[str] = None,
    location_name: Optional[str] = None,
    district: Optional[str] = None,
    seasonal_budget: Optional[float] = None,
    preferences_update: Optional[Dict[str, Any]] = None,
    clear_fields: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Create, update, or selectively clear fields in farmer_profile persistently."""
    now = datetime.utcnow().isoformat()
    current = get_farmer_profile()
    clear_set = set(clear_fields or [])

    new_name = None if "farmer_name" in clear_set else (farmer_name if farmer_name is not None else current["farmer_name"])
    new_lang = None if "preferred_language" in clear_set else (preferred_language if preferred_language is not None else current["preferred_language"])
    new_loc = None if "location_name" in clear_set else (location_name if location_name is not None else current["location_name"])
    new_dist = None if "district" in clear_set else (district if district is not None else current["district"])
    new_budget = None if "seasonal_budget" in clear_set else (
        round(float(seasonal_budget), 2) if seasonal_budget is not None else current["seasonal_budget"]
    )

    prefs = dict(current.get("preferences") or {})
    if "preferences" in clear_set:
        prefs = {}
    elif preferences_update:
        for k, v in preferences_update.items():
            if v is None:
                prefs.pop(k, None)
            else:
                prefs[k] = v

    with sqlite3.connect(get_db_path()) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO farmer_profile (id, farmer_name, preferred_language, location_name, district, seasonal_budget, preferences_json, updated_at)
            VALUES (1, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                farmer_name = excluded.farmer_name,
                preferred_language = excluded.preferred_language,
                location_name = excluded.location_name,
                district = excluded.district,
                seasonal_budget = excluded.seasonal_budget,
                preferences_json = excluded.preferences_json,
                updated_at = excluded.updated_at
            """,
            (new_name, new_lang, new_loc, new_dist, new_budget, json.dumps(prefs, ensure_ascii=False), now),
        )
        conn.commit()
    return get_farmer_profile()


def clear_farmer_profile(include_plots: bool = False) -> None:
    """Delete persisted farmer profile (and optionally soft-delete all plots)."""
    with sqlite3.connect(get_db_path()) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM farmer_profile WHERE id = 1")
        if include_plots:
            cursor.execute("UPDATE farm_plots SET is_deleted = 1")
        conn.commit()


def upsert_farm_plot(
    plot_name: Optional[str] = None,
    crop: Optional[str] = None,
    acreage: Optional[float] = None,
    sowing_date: Optional[str] = None,
    soil_type: Optional[str] = None,
    irrigation_type: Optional[str] = None,
    budget: Optional[float] = None,
    notes: Optional[str] = None,
    plot_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Create or update a persistent farm plot record (crop, acreage, sowing date, budget)."""
    now = datetime.utcnow().isoformat()
    with sqlite3.connect(get_db_path()) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        existing = None
        if plot_id is not None:
            cursor.execute("SELECT * FROM farm_plots WHERE id = ? AND is_deleted = 0", (int(plot_id),))
            existing = cursor.fetchone()
        elif plot_name:
            cursor.execute(
                "SELECT * FROM farm_plots WHERE LOWER(plot_name) = ? AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
                (plot_name.lower().strip(),),
            )
            existing = cursor.fetchone()
        elif crop:
            cursor.execute(
                "SELECT * FROM farm_plots WHERE LOWER(crop) = ? AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
                (crop.lower().strip(),),
            )
            existing = cursor.fetchone()

        if existing:
            prev = dict(existing)
            upd_name = plot_name.strip() if plot_name else prev["plot_name"]
            upd_crop = crop.lower().strip() if crop else prev["crop"]
            upd_acre = round(float(acreage), 2) if acreage is not None else prev["acreage"]
            upd_sow = sowing_date if sowing_date is not None else prev["sowing_date"]
            upd_soil = soil_type if soil_type is not None else prev["soil_type"]
            upd_irrig = irrigation_type if irrigation_type is not None else prev["irrigation_type"]
            upd_budget = round(float(budget), 2) if budget is not None else prev["budget"]
            upd_notes = notes if notes is not None else prev["notes"]

            cursor.execute(
                """
                UPDATE farm_plots
                SET plot_name = ?, crop = ?, acreage = ?, sowing_date = ?,
                    soil_type = ?, irrigation_type = ?, budget = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (upd_name, upd_crop, upd_acre, upd_sow, upd_soil, upd_irrig, upd_budget, upd_notes, now, prev["id"]),
            )
            conn.commit()
            cursor.execute("SELECT * FROM farm_plots WHERE id = ?", (prev["id"],))
            return {"action": "updated", "plot": dict(cursor.fetchone())}

        # Insert new plot
        cursor.execute("SELECT COUNT(*) FROM farm_plots WHERE is_deleted = 0")
        count = int(cursor.fetchone()[0] or 0)
        final_name = (plot_name or (f"{crop.title()} Plot" if crop else f"Plot {count + 1}")).strip()
        cursor.execute(
            """
            INSERT INTO farm_plots
            (plot_name, crop, acreage, sowing_date, soil_type, irrigation_type, budget, notes, is_deleted, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                final_name,
                crop.lower().strip() if crop else None,
                round(float(acreage), 2) if acreage is not None else None,
                sowing_date,
                soil_type,
                irrigation_type,
                round(float(budget), 2) if budget is not None else None,
                notes,
                now,
                now,
            ),
        )
        new_id = cursor.lastrowid
        conn.commit()
        cursor.execute("SELECT * FROM farm_plots WHERE id = ?", (new_id,))
        return {"action": "created", "plot": dict(cursor.fetchone())}


def get_farm_plots(crop: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve active farm plots from persistent SQLite storage."""
    try:
        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if crop:
                cursor.execute(
                    "SELECT * FROM farm_plots WHERE is_deleted = 0 AND LOWER(crop) = ? ORDER BY id ASC",
                    (crop.lower().strip(),),
                )
            else:
                cursor.execute("SELECT * FROM farm_plots WHERE is_deleted = 0 ORDER BY id ASC")
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.warning(f"Could not fetch farm plots: {e}")
        return []


def delete_farm_plot(
    plot_id: Optional[int] = None,
    plot_name: Optional[str] = None,
    crop: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Soft-delete a farm plot record by ID, plot name, or crop."""
    try:
        with sqlite3.connect(get_db_path()) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            target = None
            if plot_id is not None:
                cursor.execute("SELECT * FROM farm_plots WHERE id = ? AND is_deleted = 0", (int(plot_id),))
                target = cursor.fetchone()
            elif plot_name:
                cursor.execute(
                    "SELECT * FROM farm_plots WHERE LOWER(plot_name) LIKE ? AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
                    (f"%{plot_name.lower().strip()}%",),
                )
                target = cursor.fetchone()
            elif crop:
                cursor.execute(
                    "SELECT * FROM farm_plots WHERE LOWER(crop) = ? AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
                    (crop.lower().strip(),),
                )
                target = cursor.fetchone()

            if not target:
                return None

            row = dict(target)
            cursor.execute("UPDATE farm_plots SET is_deleted = 1, updated_at = ? WHERE id = ?", (datetime.utcnow().isoformat(), row["id"]))
            conn.commit()
            return row
    except Exception as e:
        logger.error(f"Failed to delete farm plot: {e}")
        raise


def get_full_farm_memory() -> Dict[str, Any]:
    """Retrieve complete farm memory snapshot: profile, plots, acreage totals, and history."""
    profile = get_farmer_profile()
    plots = get_farm_plots()
    history = get_recent_farm_activities(limit=8)

    known_acres = [float(p["acreage"]) for p in plots if p.get("acreage") is not None]
    total_acreage = round(sum(known_acres), 2) if known_acres else None
    active_crops = []
    for p in plots:
        if p.get("crop") and p["crop"] not in active_crops:
            active_crops.append(p["crop"])

    return {
        "profile": profile,
        "plots": plots,
        "total_acreage": total_acreage,
        "active_crops": active_crops,
        "recent_history": history,
    }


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
        with sqlite3.connect(get_db_path(), timeout=15.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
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
        with sqlite3.connect(get_db_path()) as conn:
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
        with sqlite3.connect(get_db_path(), timeout=15.0) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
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
        with sqlite3.connect(get_db_path()) as conn:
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
