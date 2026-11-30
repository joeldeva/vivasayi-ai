import logging
from typing import Dict, Any, Optional, List
from .. import db
from .registry import registry, ParameterSchema, ToolExecutionResult
from .expense_parser import CATEGORY_LABELS_TA

logger = logging.getLogger("vivasayi.tools.db_ops")


def _format_ledger_payload(
    title: str,
    badge: str,
    spoken_ta: str,
    spoken_en: str,
    ledger_data: Dict[str, Any],
    highlight_ids: Optional[List[int]] = None,
    filters: Optional[Dict[str, Any]] = None,
    action_note_ta: Optional[str] = None,
    action_note_en: Optional[str] = None,
) -> Dict[str, Any]:
    """Build unified expense_ledger payload with table rows and category summaries."""
    return {
        "card_title": title,
        "card_badge": badge,
        "card_data": {
            "rows": ledger_data.get("rows", []),
            "total_amount": ledger_data.get("total_amount", 0.0),
            "record_count": ledger_data.get("record_count", 0),
            "category_summary": ledger_data.get("category_summary", []),
            "highlight_ids": highlight_ids or [],
            "filters": filters or {},
            "action_note_ta": action_note_ta,
            "action_note_en": action_note_en,
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


def record_financial_transaction(
    tx_type: str,
    amount: float,
    category: str = "general",
    crop: Optional[str] = None,
    quantity: Optional[str] = None,
    notes: Optional[str] = None,
    item: Optional[str] = None,
    transaction_date: Optional[str] = None,
) -> Any:
    """Execute confirmed financial transaction write to SQLite database."""
    if float(amount) <= 0:
        return ToolExecutionResult(
            tool_name="record_financial_transaction",
            category="database",
            success=False,
            status="needs_clarification",
            error="Amount must be positive",
            spoken_text_ta="தொகை பூஜ்ஜியத்தை விட அதிகமாக இருக்க வேண்டும்.",
            spoken_text_en="Transaction amount must be greater than zero.",
        )
    res = db.record_transaction(
        tx_type=tx_type,
        amount=amount,
        category=category,
        crop=crop,
        quantity=quantity,
        notes=notes,
        item=item,
        transaction_date=transaction_date,
    )

    type_ta = "விற்பனை" if tx_type.lower() == "sale" else "செலவு"
    type_en = "sale" if tx_type.lower() == "sale" else "expense"
    crop_str = f" ({crop})" if crop else ""

    spoken_ta = f"₹{int(amount):,}{crop_str} {type_ta} கணக்கில் வெற்றிகரமாக பதிவு செய்யப்பட்டது."
    spoken_en = f"Successfully recorded {type_en} of ₹{int(amount):,}{crop_str} in farm accounts."

    return {
        "card_title": f"கணக்கு பதிவு (Transaction Recorded: {type_en.capitalize()})",
        "card_badge": "DATABASE SAVED",
        "card_data": {
            "id": res["id"],
            "type": res["type"],
            "item": res.get("item"),
            "amount": res["amount"],
            "category": res["category"],
            "crop": crop,
            "quantity": quantity,
            "notes": notes,
            "transaction_date": res.get("transaction_date"),
            "timestamp": res["timestamp"],
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
        "raw": res,
    }


def record_expenses_batch(
    entries: List[Dict[str, Any]],
    ambiguous: Optional[List[Dict[str, Any]]] = None,
    confirmed: bool = False,
) -> Any:
    """
    Voice-first multi-expense bookkeeping tool:
    1. Clarifies ambiguity (missing amount or missing item/category) if detected.
    2. Reads back all parsed entries with backend-computed total before confirmation.
    3. On confirmation, saves entries atomically to SQLite, prevents duplicates,
       and renders expense tables + category summaries automatically.
    """
    ambiguous = ambiguous or []

    # 1. Ambiguity Clarification Gate
    if ambiguous:
        first_amb = ambiguous[0]
        if first_amb.get("missing") == "amount":
            item_name = first_amb.get("item", "பொருள்")
            ta_prompt = f"'{item_name}' செலவுக்கு எத்தனை ரூபாய் ஆனது என்று சொல்லுங்கள்?"
            en_prompt = f"How much did you spend on {item_name}?"
            missing_slot = "expense_amount"
        else:
            amt = int(first_amb.get("amount", 0))
            ta_prompt = f"₹{amt:,} எதற்காக செலவு செய்தீர்கள்? (உரம், விதை, கூலி, மருந்து அல்லது டீசல்?)"
            en_prompt = f"What was the ₹{amt:,} expense for? (fertilizer, seeds, labor, pesticide, or diesel?)"
            missing_slot = "expense_item"

        return ToolExecutionResult(
            tool_name="record_expenses_batch",
            category="database",
            success=False,
            status="needs_clarification",
            error=f"Ambiguous expense slot: {missing_slot}",
            spoken_text_ta=ta_prompt,
            spoken_text_en=en_prompt,
            pending_action={
                "type": "expense_clarification",
                "entries": entries,
                "ambiguous": ambiguous,
                "missing_slot": missing_slot,
            },
            ui_card={
                "type": "clarification",
                "title": "செலவு விளக்கம் தேவை (Clarify Expense)",
                "badge": "CLARIFICATION NEEDED",
                "data": {
                    "missing_parameter": missing_slot,
                    "prompt": ta_prompt,
                    "partial_entries": entries,
                    "ambiguous_clause": first_amb,
                },
            },
        )

    if not entries:
        return ToolExecutionResult(
            tool_name="record_expenses_batch",
            category="database",
            success=False,
            status="needs_clarification",
            error="No expenses extracted",
            spoken_text_ta="எந்த செலவு விவரமும் தெளிவாக புரியவில்லை. பொருள் மற்றும் தொகையை மீண்டும் சொல்லுங்கள்.",
            spoken_text_en="I couldn't catch the expense item and amount. Please say what you bought and how much it cost.",
            ui_card={
                "type": "clarification",
                "title": "செலவு விவரம் தேவை",
                "badge": "CLARIFICATION",
                "data": {"prompt": "பொருள் மற்றும் தொகையை மீண்டும் சொல்லுங்கள்."},
            },
        )

    # Backend arithmetic ONLY
    staged_total = round(sum(float(e["amount"]) for e in entries), 2)

    # 2. Read-Back & Confirmation Gate
    if not confirmed:
        readback_items_ta = []
        readback_items_en = []
        for idx, e in enumerate(entries, start=1):
            cat_ta = CATEGORY_LABELS_TA.get(e.get("category", "general"), e.get("category", "general"))
            amt_str = f"₹{int(round(float(e['amount']))):,}"
            crop_part = f" [{e['crop']}]" if e.get("crop") else ""
            readback_items_ta.append(f"{idx}) {e['item']} ({cat_ta}) {amt_str}{crop_part}")
            readback_items_en.append(f"{idx}) {e['item']} ({e.get('category', 'general')}) {amt_str}{crop_part}")

        date_str = entries[0].get("transaction_date", "")
        summary_ta = (
            f"உறுதிப்படுத்தல் ({date_str}): "
            + ", ".join(readback_items_ta)
            + f". மொத்தம் {len(entries)} செலவுகள், கூட்டுத்தொகை ₹{int(round(staged_total)):,}. "
            + "இவற்றை கணக்கில் பதிவு செய்யட்டுமா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
        )
        summary_en = (
            f"Read-back ({date_str}): "
            + ", ".join(readback_items_en)
            + f". Total across {len(entries)} item(s): ₹{int(round(staged_total)):,}. "
            + "Shall I save these entries? Say 'yes' or 'cancel'."
        )

        return ToolExecutionResult(
            tool_name="record_expenses_batch",
            category="database",
            success=True,
            status="needs_confirmation",
            spoken_text_ta=summary_ta,
            spoken_text_en=summary_en,
            pending_action={
                "tool_name": "record_expenses_batch",
                "arguments": {"entries": entries, "confirmed": True},
                "summary_ta": summary_ta,
                "summary_en": summary_en,
            },
            ui_card={
                "type": "confirmation_request",
                "title": f"செலவுகள் உறுதிப்படுத்தல் ({len(entries)} பதிவுகள்)",
                "badge": "READ-BACK CONFIRMATION",
                "data": {
                    "is_batch": True,
                    "entries": entries,
                    "batch_total": staged_total,
                    "transaction_date": date_str,
                    "crop": entries[0].get("crop"),
                },
            },
        )

    # 3. Atomic SQLite Write + Duplicate Prevention
    write_result = db.record_expenses_batch(entries)
    inserted = write_result["inserted"]
    duplicates = write_result["duplicates"]
    batch_total = write_result["batch_total"]
    highlight_ids = [r["id"] for r in inserted]

    # Retrieve refreshed expense table & category breakdown
    ledger = db.query_expenses(limit=15)

    if len(inserted) == 0 and len(duplicates) > 0:
        dup_names = ", ".join(d["item"] for d in duplicates)
        spoken_ta = f"எச்சரிக்கை: {dup_names} ஆகியவை ஏற்கனவே இதே தேதியில் கணக்கில் உள்ளன. நகல் பதிவு (Duplicate) தவிர்க்கப்பட்டது."
        spoken_en = f"Duplicate prevented: {dup_names} already recorded for this date. No duplicate rows were added."
        return ToolExecutionResult(
            tool_name="record_expenses_batch",
            category="database",
            success=True,
            status="success",
            data={"write_result": write_result, "ledger": ledger},
            spoken_text_ta=spoken_ta,
            spoken_text_en=spoken_en,
            ui_card={
                "type": "expense_ledger",
                "title": "நகல் பதிவு தவிர்க்கப்பட்டது (Duplicate Prevented)",
                "badge": "DUPLICATE PREVENTED",
                "data": {
                    "rows": ledger.get("rows", []),
                    "total_amount": ledger.get("total_amount", 0.0),
                    "record_count": ledger.get("record_count", 0),
                    "category_summary": ledger.get("category_summary", []),
                    "highlight_ids": [],
                    "action_note_ta": spoken_ta,
                    "action_note_en": spoken_en,
                },
            },
        )

    dup_note_ta = f" ({len(duplicates)} நகல் பதிவு தவிர்க்கப்பட்டது.)" if duplicates else ""
    dup_note_en = f" ({len(duplicates)} duplicate skipped.)" if duplicates else ""
    spoken_ta = f"{len(inserted)} செலவு பதிவுகள் (மொத்தம் ₹{int(round(batch_total)):,}) பாதுகாப்பாக சேமிக்கப்பட்டன.{dup_note_ta} ஒட்டுமொத்த செலவு ₹{int(round(ledger['total_amount'])):,}."
    spoken_en = f"Atomically saved {len(inserted)} expense(s) totaling ₹{int(round(batch_total)):,}.{dup_note_en} Ledger total is now ₹{int(round(ledger['total_amount'])):,}."

    return ToolExecutionResult(
        tool_name="record_expenses_batch",
        category="database",
        success=True,
        status="success",
        data={"write_result": write_result, "ledger": ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": f"பண்ணை செலவுப் பட்டியல் ({len(inserted)} புதிய பதிவுகள்)",
            "badge": "ATOMICALLY SAVED",
            "data": {
                "rows": ledger.get("rows", []),
                "total_amount": ledger.get("total_amount", 0.0),
                "record_count": ledger.get("record_count", 0),
                "category_summary": ledger.get("category_summary", []),
                "highlight_ids": highlight_ids,
                "action_note_ta": spoken_ta,
                "action_note_en": spoken_en,
            },
        },
    )


def query_expenses(
    crop: Optional[str] = None,
    category: Optional[str] = None,
    item_query: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 25,
) -> Any:
    """Search and filter farm expenses with backend-computed totals and category breakdowns."""
    ledger = db.query_expenses(
        crop=crop,
        category=category,
        item_query=item_query,
        date_from=date_from,
        date_to=date_to,
        tx_type="expense",
        limit=limit,
    )
    count = ledger["record_count"]
    total = ledger["total_amount"]

    filter_parts_ta = []
    filter_parts_en = []
    if crop:
        filter_parts_ta.append(f"{crop} பயிர்")
        filter_parts_en.append(crop)
    if category:
        filter_parts_ta.append(CATEGORY_LABELS_TA.get(category, category))
        filter_parts_en.append(category)
    if item_query:
        filter_parts_ta.append(item_query)
        filter_parts_en.append(item_query)
    if date_from:
        filter_parts_ta.append(f"{date_from} முதல்")
        filter_parts_en.append(f"from {date_from}")

    scope_ta = " • ".join(filter_parts_ta) if filter_parts_ta else "அனைத்து"
    scope_en = " • ".join(filter_parts_en) if filter_parts_en else "all"

    if count == 0:
        spoken_ta = f"{scope_ta} செலவு பதிவுகள் எதுவும் கிடைக்கவில்லை."
        spoken_en = f"No expense records found for {scope_en}."
    else:
        top_cat = ledger["category_summary"][0] if ledger["category_summary"] else None
        cat_phrase_ta = ""
        cat_phrase_en = ""
        if top_cat:
            top_cat_ta = CATEGORY_LABELS_TA.get(top_cat["category"], top_cat["category"])
            cat_phrase_ta = f" அதிகபட்சமாக {top_cat_ta} பிரிவில் ₹{int(round(top_cat['total'])):,} ({top_cat['percentage']}%) செலவாகியுள்ளது."
            cat_phrase_en = f" Highest category is {top_cat['category']} at ₹{int(round(top_cat['total'])):,} ({top_cat['percentage']}%)."
        spoken_ta = f"{scope_ta} செலவுகள்: {count} பதிவுகளில் மொத்தம் ₹{int(round(total)):,}.{cat_phrase_ta}"
        spoken_en = f"Found {count} {scope_en} expense(s) totaling ₹{int(round(total)):,}.{cat_phrase_en}"

    return ToolExecutionResult(
        tool_name="query_expenses",
        category="database",
        success=True,
        status="success",
        data=ledger,
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": "பண்ணை செலவுப் பட்டியல் (Expense Ledger)",
            "badge": f"FILTERED ({count})" if filter_parts_en else f"LEDGER ({count})",
            "data": {
                "rows": ledger["rows"],
                "total_amount": total,
                "record_count": count,
                "category_summary": ledger["category_summary"],
                "filters": {
                    "crop": crop,
                    "category": category,
                    "item_query": item_query,
                    "date_from": date_from,
                    "date_to": date_to,
                },
            },
        },
    )


def correct_expense(
    expense_id: Optional[int] = None,
    item_match: Optional[str] = None,
    amount: Optional[float] = None,
    item: Optional[str] = None,
    category: Optional[str] = None,
    crop: Optional[str] = None,
    transaction_date: Optional[str] = None,
) -> Any:
    """Update/correct an expense entry in SQLite and record undo state."""
    res = db.update_expense(
        expense_id=expense_id,
        item_match=item_match,
        amount=amount,
        item=item,
        category=category,
        crop=crop,
        transaction_date=transaction_date,
    )
    if not res:
        return ToolExecutionResult(
            tool_name="correct_expense",
            category="database",
            success=False,
            status="error",
            spoken_text_ta="திருத்தம் செய்ய பொருத்தமான செலவுப் பதிவு கிடைக்கவில்லை.",
            spoken_text_en="Could not find a matching expense entry to update.",
        )

    upd = res["updated"]
    prev = res["previous"]
    ledger = db.query_expenses(limit=15)

    spoken_ta = f"பதிவு #{upd['id']} ({upd['item']}) ₹{int(round(prev['amount'])):,}லிருந்து ₹{int(round(upd['amount'])):,} ஆக திருத்தப்பட்டது."
    spoken_en = f"Updated expense #{upd['id']} ({upd['item']}) from ₹{int(round(prev['amount'])):,} to ₹{int(round(upd['amount'])):,}."

    return ToolExecutionResult(
        tool_name="correct_expense",
        category="database",
        success=True,
        status="success",
        data={"updated": upd, "previous": prev, "ledger": ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": f"செலவு திருத்தப்பட்டது (#{upd['id']})",
            "badge": "CORRECTED",
            "data": {
                "rows": ledger["rows"],
                "total_amount": ledger["total_amount"],
                "record_count": ledger["record_count"],
                "category_summary": ledger["category_summary"],
                "highlight_ids": [upd["id"]],
                "action_note_ta": spoken_ta,
                "action_note_en": spoken_en,
            },
        },
    )


def delete_expense(
    expense_id: Optional[int] = None,
    item_match: Optional[str] = None,
) -> Any:
    """Soft-delete an expense entry and enable instant spoken undo."""
    res = db.soft_delete_expense(expense_id=expense_id, item_match=item_match)
    if not res:
        return ToolExecutionResult(
            tool_name="delete_expense",
            category="database",
            success=False,
            status="error",
            spoken_text_ta="நீக்குவதற்கு பொருத்தமான செலவுப் பதிவு கிடைக்கவில்லை.",
            spoken_text_en="Could not find a matching expense entry to delete.",
        )

    deleted = res["deleted"]
    item_label = deleted.get("item") or deleted.get("category")
    ledger = db.query_expenses(limit=15)

    spoken_ta = f"பதிவு #{deleted['id']} ({item_label} ₹{int(round(deleted['amount'])):,}) நீக்கப்பட்டது. திரும்பப் பெற 'திரும்பப் பெறு' அல்லது 'undo' என்று சொல்லுங்கள்."
    spoken_en = f"Deleted expense #{deleted['id']} ({item_label} ₹{int(round(deleted['amount'])):,}). Say 'undo' to restore it."

    return ToolExecutionResult(
        tool_name="delete_expense",
        category="database",
        success=True,
        status="success",
        data={"deleted": deleted, "ledger": ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": f"பதிவு நீக்கப்பட்டது (#{deleted['id']})",
            "badge": "DELETED (UNDO READY)",
            "data": {
                "rows": ledger["rows"],
                "total_amount": ledger["total_amount"],
                "record_count": ledger["record_count"],
                "category_summary": ledger["category_summary"],
                "action_note_ta": spoken_ta,
                "action_note_en": spoken_en,
            },
        },
    )


def undo_bookkeeping() -> Any:
    """Undo the last bookkeeping insert, edit, or delete."""
    undo_res = db.undo_last_bookkeeping_action()
    ledger = db.query_expenses(limit=15)

    if not undo_res.get("undone"):
        spoken_ta = "திரும்பப் பெற கூடிய சமீபத்திய கணக்கு மாற்றங்கள் எதுவும் இல்லை."
        spoken_en = "There are no recent bookkeeping changes available to undo."
        return ToolExecutionResult(
            tool_name="undo_bookkeeping",
            category="database",
            success=False,
            status="success",
            spoken_text_ta=spoken_ta,
            spoken_text_en=spoken_en,
            ui_card={
                "type": "expense_ledger",
                "title": "பண்ணை செலவுப் பட்டியல் (Expense Ledger)",
                "badge": "NOTHING TO UNDO",
                "data": {
                    "rows": ledger["rows"],
                    "total_amount": ledger["total_amount"],
                    "record_count": ledger["record_count"],
                    "category_summary": ledger["category_summary"],
                    "action_note_ta": spoken_ta,
                    "action_note_en": spoken_en,
                },
            },
        )

    desc = undo_res["description"]
    spoken_ta = f"முந்தைய மாற்றம் திரும்பப் பெறப்பட்டது ({desc}). தற்போதைய மொத்த செலவு ₹{int(round(ledger['total_amount'])):,}."
    spoken_en = f"Undid last action ({desc}). Current total expenses: ₹{int(round(ledger['total_amount'])):,}."

    return ToolExecutionResult(
        tool_name="undo_bookkeeping",
        category="database",
        success=True,
        status="success",
        data={"undo": undo_res, "ledger": ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": "மாற்றம் திரும்பப் பெறப்பட்டது (Undo Applied)",
            "badge": "UNDO APPLIED",
            "data": {
                "rows": ledger["rows"],
                "total_amount": ledger["total_amount"],
                "record_count": ledger["record_count"],
                "category_summary": ledger["category_summary"],
                "highlight_ids": undo_res.get("affected_ids", []),
                "action_note_ta": spoken_ta,
                "action_note_en": spoken_en,
            },
        },
    )


def get_financial_summary(days: int = 30) -> Dict[str, Any]:
    """Retrieve farm financial performance summary and category totals from SQLite (isolated from household)."""
    summary = db.get_financial_summary(days=days, ledger_scope="farm")
    sales = summary.get("total_sales", 0.0)
    received = summary.get("total_received", sales)
    outstanding = summary.get("total_outstanding", 0.0)
    expenses = summary.get("total_expenses", 0.0)
    profit = summary.get("net_profit", 0.0)

    bal_ta = f" நிலுவை பாக்கி ₹{int(round(outstanding)):,}." if outstanding > 0 else ""
    bal_en = f" Outstanding receivable: ₹{int(round(outstanding)):,}." if outstanding > 0 else ""

    spoken_ta = f"பண்ணை கணக்கு ({days} நாட்கள்): மொத்த விற்பனை ₹{int(round(sales)):,} (பெற்றது ₹{int(round(received)):,}), செலவு ₹{int(round(expenses)):,}. நிகர லாபம் ₹{int(round(profit)):,}.{bal_ta}"
    spoken_en = f"Farm accounts ({days} days): total sales ₹{int(round(sales)):,} (received ₹{int(round(received)):,}), expenses ₹{int(round(expenses)):,}, net profit ₹{int(round(profit)):,}.{bal_en}"

    return {
        "card_title": f"பண்ணை கணக்கு சுருக்கம் ({days} Days Farm Summary)",
        "card_badge": "FARM LEDGER SUMMARY",
        "card_data": {
            "ledger_scope": "farm",
            "total_sales": sales,
            "total_received": received,
            "total_outstanding": outstanding,
            "total_expenses": expenses,
            "net_profit": profit,
            "transaction_count": summary.get("transaction_count", 0),
            "recent_transactions": summary.get("recent_transactions", []),
            "category_summary": summary.get("category_summary", []),
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


# ==============================================================================
# Voice-Controlled Farm Sales, Payments & Household Isolation Tools
# ==============================================================================

def _build_revenue_card(
    title: str,
    badge: str,
    spoken_ta: str,
    spoken_en: str,
    revenue_data: Dict[str, Any],
    highlight_ids: Optional[List[int]] = None,
    filters: Optional[Dict[str, Any]] = None,
    action_note_ta: Optional[str] = None,
    action_note_en: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "type": "revenue_ledger",
        "title": title,
        "badge": badge,
        "data": {
            "rows": revenue_data.get("rows", []),
            "payment_summary": revenue_data.get("payment_summary", {}),
            "highlight_ids": highlight_ids or [],
            "filters": filters or {},
            "action_note_ta": action_note_ta,
            "action_note_en": action_note_en,
        },
    }


def record_sale(
    crop: Optional[str] = None,
    quantity_value: float = 1.0,
    quantity_unit: str = "units",
    unit_price: Optional[float] = None,
    total_amount: Optional[float] = None,
    received_amount: Optional[float] = None,
    buyer: str = "General Buyer",
    sale_date: Optional[str] = None,
    notes: Optional[str] = None,
    confirmed: bool = False,
) -> Any:
    """
    Record a farm crop sale with deterministic total/balance calculation and confirmation read-back.
    Automatically renders revenue tables and payment summaries upon saving.
    """
    if not crop:
        return ToolExecutionResult(
            tool_name="record_sale",
            category="database",
            success=False,
            status="needs_clarification",
            error="Missing crop",
            spoken_text_ta="எந்த பயிரை விற்பனை செய்தீர்கள் என்று சொல்லுங்கள்?",
            spoken_text_en="Which crop did you sell?",
            ui_card={"type": "clarification", "title": "பயிர் விவரம் தேவை", "badge": "SALES", "data": {"missing_parameter": "crop", "prompt": "எந்த பயிரை விற்பனை செய்தீர்கள்?"}},
        )

    if unit_price is None and total_amount is None:
        return ToolExecutionResult(
            tool_name="record_sale",
            category="database",
            success=False,
            status="needs_clarification",
            error="Missing price",
            spoken_text_ta=f"{crop} விற்பனை விலை (ஒரு அலகு விலை அல்லது மொத்த தொகை) எவ்வளவு என்று சொல்லுங்கள்?",
            spoken_text_en=f"What was the unit price or total sale amount for {crop}?",
            ui_card={"type": "clarification", "title": "விற்பனை விலை தேவை", "badge": "SALES", "data": {"missing_parameter": "price", "prompt": "விற்பனை விலை அல்லது மொத்த தொகை எவ்வளவு?"}},
        )

    if quantity_value is None or float(quantity_value) <= 0:
        return ToolExecutionResult(
            tool_name="record_sale",
            category="database",
            success=False,
            status="needs_clarification",
            error="Quantity must be greater than zero",
            spoken_text_ta="விற்பனை அளவு பூஜ்ஜியத்தை விட அதிகமாக இருக்க வேண்டும்.",
            spoken_text_en="Sale quantity must be greater than zero.",
        )

    if (unit_price is not None and float(unit_price) <= 0) or (total_amount is not None and float(total_amount) <= 0):
        return ToolExecutionResult(
            tool_name="record_sale",
            category="database",
            success=False,
            status="needs_clarification",
            error="Price or total amount must be greater than zero",
            spoken_text_ta="விற்பனை விலை மற்றும் மொத்த தொகை பூஜ்ஜியத்தை விட அதிகமாக இருக்க வேண்டும்.",
            spoken_text_en="Sale price and total amount must be greater than zero.",
        )

    q_val = round(float(quantity_value), 2)
    u_price = round(float(unit_price), 2) if unit_price is not None else round(float(total_amount) / q_val, 2)
    calc_total = round(q_val * u_price, 2) if unit_price is not None else round(float(total_amount), 2)
    rec_amt = round(min(calc_total, max(0.0, float(received_amount))), 2) if received_amount is not None else calc_total
    bal_amt = round(max(0.0, calc_total - rec_amt), 2)
    s_date = sale_date or db.datetime.now().strftime("%Y-%m-%d")
    q_disp = f"{int(q_val) if q_val == int(q_val) else q_val} {quantity_unit}".strip()

    if not confirmed:
        pay_status_ta = "முழு தொகை பெறப்பட்டது" if bal_amt == 0 else ("முழு கடன் / பாக்கி" if rec_amt == 0 else f"பெற்றது ₹{int(round(rec_amt)):,}, பாக்கி ₹{int(round(bal_amt)):,}")
        pay_status_en = "paid in full" if bal_amt == 0 else ("unpaid credit" if rec_amt == 0 else f"received ₹{int(round(rec_amt)):,}, balance due ₹{int(round(bal_amt)):,}")

        summary_ta = (
            f"விற்பனை உறுதிப்படுத்தல் ({s_date}): {buyer}-க்கு {q_disp} {crop}, "
            f"அலகு விலை ₹{int(round(u_price)):,}, மொத்த தொகை ₹{int(round(calc_total)):,}. "
            f"நிலை: {pay_status_ta}. கணக்கில் பதிவு செய்யட்டுமா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
        )
        summary_en = (
            f"Confirm sale ({s_date}): {q_disp} of {crop} to {buyer} at ₹{int(round(u_price)):,} each, "
            f"total ₹{int(round(calc_total)):,} ({pay_status_en}). Save this sale? Say 'yes' or 'cancel'."
        )
        return ToolExecutionResult(
            tool_name="record_sale",
            category="database",
            success=True,
            status="needs_confirmation",
            spoken_text_ta=summary_ta,
            spoken_text_en=summary_en,
            pending_action={
                "tool_name": "record_sale",
                "arguments": {
                    "crop": crop,
                    "quantity_value": q_val,
                    "quantity_unit": quantity_unit,
                    "unit_price": u_price,
                    "total_amount": calc_total,
                    "received_amount": rec_amt,
                    "buyer": buyer,
                    "sale_date": s_date,
                    "notes": notes,
                    "confirmed": True,
                },
                "summary_ta": summary_ta,
                "summary_en": summary_en,
            },
            ui_card={
                "type": "confirmation_request",
                "title": f"விற்பனை உறுதிப்படுத்தல் ({crop})",
                "badge": "SALE READ-BACK",
                "data": {
                    "is_sale": True,
                    "crop": crop,
                    "quantity_display": q_disp,
                    "unit_price": u_price,
                    "total_amount": calc_total,
                    "received_amount": rec_amt,
                    "outstanding_balance": bal_amt,
                    "buyer": buyer,
                    "sale_date": s_date,
                },
            },
        )

    res = db.record_sale(
        crop=crop,
        quantity_value=q_val,
        quantity_unit=quantity_unit,
        unit_price=u_price,
        total_amount=calc_total,
        received_amount=rec_amt,
        buyer=buyer,
        sale_date=s_date,
        notes=notes,
    )
    sale_row = res["sale"]
    rev_ledger = db.query_sales_revenue(limit=20)
    ps = rev_ledger["payment_summary"]

    if res.get("duplicate"):
        spoken_ta = f"எச்சரிக்கை: {buyer}-க்கான இதே {crop} விற்பனை ஏற்கனவே பதிவு செய்யப்பட்டுள்ளது (Duplicate prevented)."
        spoken_en = f"Duplicate sale prevented: this {crop} sale to {buyer} on {s_date} is already recorded."
        badge = "DUPLICATE PREVENTED"
        highlights = []
    else:
        spoken_ta = (
            f"விற்பனை #{sale_row['id']} பதிவு செய்யப்பட்டது: {buyer}-க்கு {q_disp} {crop} மொத்தம் ₹{int(round(sale_row['total_amount'])):,}. "
            f"பெற்றது ₹{int(round(sale_row['received_amount'])):,}, நிலுவை பாக்கி ₹{int(round(sale_row['outstanding_balance'])):,}."
        )
        spoken_en = (
            f"Saved sale #{sale_row['id']}: {q_disp} {crop} to {buyer} totaling ₹{int(round(sale_row['total_amount'])):,}. "
            f"Received ₹{int(round(sale_row['received_amount'])):,}, balance ₹{int(round(sale_row['outstanding_balance'])):,}."
        )
        badge = "SALE SAVED"
        highlights = [sale_row["id"]]

    return ToolExecutionResult(
        tool_name="record_sale",
        category="database",
        success=True,
        status="success",
        data={"sale": sale_row, "revenue_ledger": rev_ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card=_build_revenue_card(
            title=f"விற்பனை & வருவாய் பட்டியல் (Sales Revenue: ₹{int(round(ps['total_revenue'])):,})",
            badge=badge,
            spoken_ta=spoken_ta,
            spoken_en=spoken_en,
            revenue_data=rev_ledger,
            highlight_ids=highlights,
            action_note_ta=spoken_ta,
            action_note_en=spoken_en,
        ),
    )


def record_sale_payment(
    payment_amount: float,
    sale_id: Optional[int] = None,
    buyer: Optional[str] = None,
    crop: Optional[str] = None,
    payment_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> Any:
    """Apply a partial or final payment against an unpaid/partial farm sale."""
    res = db.record_sale_payment(
        payment_amount=payment_amount,
        sale_id=sale_id,
        buyer=buyer,
        crop=crop,
        payment_date=payment_date,
        notes=notes,
    )
    if not res:
        return ToolExecutionResult(
            tool_name="record_sale_payment",
            category="database",
            success=False,
            status="error",
            spoken_text_ta="நிலுவை பாக்கி உள்ள விற்பனை பதிவு எதுவும் கிடைக்கவில்லை.",
            spoken_text_en="Could not find an open unpaid or partial sale matching your request.",
        )

    sale = res["sale"]
    applied = res["applied_payment"]
    rev_ledger = db.query_sales_revenue(limit=20)
    status_ta = "முழுவதும் வசூலானது" if sale["outstanding_balance"] == 0 else f"மீதி பாக்கி ₹{int(round(sale['outstanding_balance'])):,}"

    spoken_ta = f"விற்பனை #{sale['id']} ({sale['buyer']}): ₹{int(round(applied)):,} வரவு வைக்கப்பட்டது. {status_ta}."
    spoken_en = f"Applied ₹{int(round(applied)):,} payment to sale #{sale['id']} ({sale['buyer']}). Remaining balance: ₹{int(round(sale['outstanding_balance'])):,}."

    return ToolExecutionResult(
        tool_name="record_sale_payment",
        category="database",
        success=True,
        status="success",
        data={"payment_result": res, "revenue_ledger": rev_ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card=_build_revenue_card(
            title=f"பாக்கி வரவு பதிவு (Payment Recorded: #{sale['id']})",
            badge="PAYMENT UPDATED",
            spoken_ta=spoken_ta,
            spoken_en=spoken_en,
            revenue_data=rev_ledger,
            highlight_ids=[sale["id"]],
            action_note_ta=spoken_ta,
            action_note_en=spoken_en,
        ),
    )


def correct_sale(
    sale_id: Optional[int] = None,
    buyer_match: Optional[str] = None,
    crop_match: Optional[str] = None,
    quantity_value: Optional[float] = None,
    unit_price: Optional[float] = None,
    total_amount: Optional[float] = None,
    received_amount: Optional[float] = None,
    buyer: Optional[str] = None,
    sale_date: Optional[str] = None,
) -> Any:
    """Correct a farm sale entry and recalculate total, received, and balance deterministically."""
    res = db.update_sale(
        sale_id=sale_id,
        buyer_match=buyer_match,
        crop_match=crop_match,
        quantity_value=quantity_value,
        unit_price=unit_price,
        total_amount=total_amount,
        received_amount=received_amount,
        buyer=buyer,
        sale_date=sale_date,
    )
    if not res:
        return ToolExecutionResult(
            tool_name="correct_sale",
            category="database",
            success=False,
            status="error",
            spoken_text_ta="திருத்தம் செய்ய பொருத்தமான விற்பனை பதிவு கிடைக்கவில்லை.",
            spoken_text_en="Could not find a matching sale record to update.",
        )

    upd = res["updated"]
    rev_ledger = db.query_sales_revenue(limit=20)
    spoken_ta = (
        f"விற்பனை #{upd['id']} திருத்தப்பட்டது: {upd['quantity_display']} {upd['crop']}, "
        f"மொத்தம் ₹{int(round(upd['total_amount'])):,}, பெற்றது ₹{int(round(upd['received_amount'])):,}, பாக்கி ₹{int(round(upd['outstanding_balance'])):,}."
    )
    spoken_en = (
        f"Updated sale #{upd['id']}: {upd['quantity_display']} {upd['crop']}, "
        f"total ₹{int(round(upd['total_amount'])):,}, received ₹{int(round(upd['received_amount'])):,}, balance ₹{int(round(upd['outstanding_balance'])):,}."
    )

    return ToolExecutionResult(
        tool_name="correct_sale",
        category="database",
        success=True,
        status="success",
        data={"updated": upd, "revenue_ledger": rev_ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card=_build_revenue_card(
            title=f"விற்பனை திருத்தப்பட்டது (#{upd['id']})",
            badge="SALE CORRECTED",
            spoken_ta=spoken_ta,
            spoken_en=spoken_en,
            revenue_data=rev_ledger,
            highlight_ids=[upd["id"]],
            action_note_ta=spoken_ta,
            action_note_en=spoken_en,
        ),
    )


def query_sales_revenue(
    crop: Optional[str] = None,
    buyer: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    payment_status_filter: Optional[str] = None,
    limit: int = 25,
) -> Any:
    """Query historical farm sales, unpaid balances, buyer dues, and revenue summaries."""
    rev_ledger = db.query_sales_revenue(
        crop=crop,
        buyer=buyer,
        date_from=date_from,
        date_to=date_to,
        payment_status_filter=payment_status_filter,
        limit=limit,
    )
    ps = rev_ledger["payment_summary"]
    count = ps["sale_count"]

    if count == 0:
        spoken_ta = "கேட்ட விவரங்களுக்கு விற்பனை அல்லது பாக்கி பதிவுகள் எதுவும் இல்லை."
        spoken_en = "No matching sales or outstanding balance records found."
    elif payment_status_filter == "unpaid_or_partial":
        spoken_ta = f"{count} நிலுவை விற்பனைகளில் மொத்தம் ₹{int(round(ps['total_outstanding'])):,} பாக்கி வரவேண்டியுள்ளது (மொத்த விற்பனை ₹{int(round(ps['total_revenue'])):,})."
        spoken_en = f"You have {count} open sale(s) with ₹{int(round(ps['total_outstanding'])):,} outstanding balance out of ₹{int(round(ps['total_revenue'])):,} total revenue."
    else:
        spoken_ta = (
            f"{count} விற்பனைகளில் மொத்த வருவாய் ₹{int(round(ps['total_revenue'])):,}. "
            f"வசூலான தொகை ₹{int(round(ps['total_received'])):,} ({ps['collection_rate_pct']}%), நிலுவை பாக்கி ₹{int(round(ps['total_outstanding'])):,}."
        )
        spoken_en = (
            f"Across {count} sale(s), total revenue is ₹{int(round(ps['total_revenue'])):,}, "
            f"received ₹{int(round(ps['total_received'])):,} ({ps['collection_rate_pct']}%), outstanding ₹{int(round(ps['total_outstanding'])):,}."
        )

    badge = "UNPAID & PARTIAL" if payment_status_filter == "unpaid_or_partial" else f"REVENUE ({count})"
    return ToolExecutionResult(
        tool_name="query_sales_revenue",
        category="database",
        success=True,
        status="success",
        data=rev_ledger,
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card=_build_revenue_card(
            title="பண்ணை விற்பனை & வருவாய் பட்டியல் (Revenue Ledger)",
            badge=badge,
            spoken_ta=spoken_ta,
            spoken_en=spoken_en,
            revenue_data=rev_ledger,
            filters={
                "crop": crop,
                "buyer": buyer,
                "date_from": date_from,
                "date_to": date_to,
                "status": payment_status_filter,
            },
        ),
    )


def record_household_expense(
    item: str,
    amount: float,
    category: str = "household",
    transaction_date: Optional[str] = None,
    confirmed: bool = False,
) -> Any:
    """Record a household/family expense separately from farm finances (ledger_scope='household')."""
    t_date = transaction_date or db.datetime.now().strftime("%Y-%m-%d")
    amt = round(float(amount), 2)
    if amt <= 0:
        return ToolExecutionResult(
            tool_name="record_household_expense",
            category="database",
            success=False,
            status="needs_clarification",
            error="Amount must be positive",
            spoken_text_ta="வீட்டுச் செலவுத் தொகை பூஜ்ஜியத்தை விட அதிகமாக இருக்க வேண்டும்.",
            spoken_text_en="Household expense amount must be greater than zero.",
        )

    if not confirmed:
        summary_ta = f"வீட்டுக் கணக்கு உறுதிப்படுத்தல் ({t_date}): {item} ₹{int(round(amt)):,} (பண்ணை கணக்கிலிருந்து தனி). பதிவு செய்யட்டுமா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
        summary_en = f"Confirm household expense ({t_date}): {item} ₹{int(round(amt)):,} (kept separate from farm accounts). Save? Say 'yes' or 'cancel'."
        return ToolExecutionResult(
            tool_name="record_household_expense",
            category="database",
            success=True,
            status="needs_confirmation",
            spoken_text_ta=summary_ta,
            spoken_text_en=summary_en,
            pending_action={
                "tool_name": "record_household_expense",
                "arguments": {
                    "item": item,
                    "amount": amt,
                    "category": category,
                    "transaction_date": t_date,
                    "confirmed": True,
                },
                "summary_ta": summary_ta,
                "summary_en": summary_en,
            },
            ui_card={
                "type": "confirmation_request",
                "title": "வீட்டுச் செலவு உறுதிப்படுத்தல் (Household Expense)",
                "badge": "HOUSEHOLD LEDGER",
                "data": {"type": "expense", "amount": amt, "crop": f"Household: {item}"},
            },
        )

    res = db.record_transaction(
        tx_type="expense",
        amount=amt,
        category=category,
        item=item,
        transaction_date=t_date,
        ledger_scope="household",
    )
    ledger = db.query_expenses(ledger_scope="household", limit=15)
    spoken_ta = f"வீட்டுக் கணக்கில் {item} ₹{int(round(amt)):,} பதிவு செய்யப்பட்டது (மொத்த வீட்டு செலவு ₹{int(round(ledger['total_amount'])):,}). இது பண்ணை கணக்கில் சேர்க்கப்படவில்லை."
    spoken_en = f"Recorded household expense {item} ₹{int(round(amt)):,} (total household ₹{int(round(ledger['total_amount'])):,}). Farm finances remain separate."

    return ToolExecutionResult(
        tool_name="record_household_expense",
        category="database",
        success=True,
        status="success",
        data={"raw": res, "ledger": ledger},
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": "வீட்டுக் கணக்கு பட்டியல் (Household Ledger)",
            "badge": "HOUSEHOLD (SEPARATE)",
            "data": {
                "rows": ledger["rows"],
                "total_amount": ledger["total_amount"],
                "record_count": ledger["record_count"],
                "category_summary": ledger["category_summary"],
                "highlight_ids": [res["id"]],
                "action_note_ta": spoken_ta,
                "action_note_en": spoken_en,
            },
        },
    )


def query_household_finances(limit: int = 20) -> Any:
    """Retrieve isolated household expenses without mixing with farm accounts."""
    ledger = db.query_expenses(ledger_scope="household", limit=limit)
    spoken_ta = f"வீட்டுக் கணக்கு: {ledger['record_count']} பதிவுகளில் மொத்தம் ₹{int(round(ledger['total_amount'])):,} செலவாகியுள்ளது (பண்ணை கணக்கிலிருந்து தனி)."
    spoken_en = f"Household ledger: {ledger['record_count']} entries totaling ₹{int(round(ledger['total_amount'])):,} (isolated from farm accounts)."
    return ToolExecutionResult(
        tool_name="query_household_finances",
        category="database",
        success=True,
        status="success",
        data=ledger,
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "expense_ledger",
            "title": "வீட்டுக் கணக்கு பட்டியல் (Household Ledger)",
            "badge": f"HOUSEHOLD ({ledger['record_count']})",
            "data": {
                "rows": ledger["rows"],
                "total_amount": ledger["total_amount"],
                "record_count": ledger["record_count"],
                "category_summary": ledger["category_summary"],
            },
        },
    )


def log_farm_activity(activity: str, crop: Optional[str] = None, details: Optional[str] = None) -> Dict[str, Any]:
    """Log an agricultural activity in the farm diary."""
    res = db.log_farm_activity(activity=activity, crop=crop, details=details)
    crop_str = f" for {crop}" if crop else ""
    spoken_ta = f"பண்ணை குறிப்பு: {activity}{' (' + crop + ')' if crop else ''} வெற்றிகரமாக குறிக்கப்பட்டது."
    spoken_en = f"Farm diary updated: logged {activity}{crop_str}."

    return {
        "card_title": "பண்ணை குறிப்பேடு (Farm Diary Entry)",
        "card_badge": "DIARY SAVED",
        "card_data": {
            "id": res["id"],
            "activity": activity,
            "crop": crop,
            "details": details,
            "timestamp": res["timestamp"],
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


def get_farm_activities(limit: int = 5) -> Dict[str, Any]:
    """Retrieve recent farm activities from SQLite diary."""
    activities = db.get_recent_farm_activities(limit=limit)
    count = len(activities)
    if count == 0:
        spoken_ta = "பண்ணை குறிப்பேட்டில் சமீபத்திய பதிவுகள் எதுவும் இல்லை."
        spoken_en = "There are no recent entries in your farm diary."
    else:
        recent_names = ", ".join([a["activity"] for a in activities[:2]])
        spoken_ta = f"சமீபத்தில் பதிவு செய்யப்பட்ட பணிகள்: {recent_names}."
        spoken_en = f"Recent farm diary entries include: {recent_names}."

    return {
        "card_title": "சமீபத்திய பணிகள் (Recent Farm Activities)",
        "card_badge": "FARM DIARY",
        "card_data": {
            "count": count,
            "activities": activities,
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


# Register tools in registry
registry.register(
    name="record_financial_transaction",
    category="database",
    description="Record a single financial expense or crop sale in farm accounts. Requires farmer confirmation before write.",
    parameters=[
        ParameterSchema(
            name="tx_type",
            type="string",
            description="Type of transaction: 'expense' or 'sale'",
            required=True,
            enum=["expense", "sale"],
            clarification_prompt_ta="இது விற்பனையா அல்லது செலவா என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify if this is an expense or a sale.",
        ),
        ParameterSchema(
            name="amount",
            type="number",
            description="Transaction amount in Indian Rupees (INR)",
            required=True,
            clarification_prompt_ta="தொகை எத்தனை ரூபாய் என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify the amount in Rupees.",
        ),
        ParameterSchema(
            name="category",
            type="string",
            description="Category (e.g., seeds, fertilizer, labor, harvest, sales, pesticide)",
            required=False,
            default="general",
        ),
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name associated with this transaction",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="quantity",
            type="string",
            description="Quantity and unit",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="notes",
            type="string",
            description="Additional notes",
            required=False,
            default=None,
        ),
    ],
    handler=record_financial_transaction,
    ui_card_type="financial_transaction",
    requires_confirmation=True,
)

registry.register(
    name="record_expenses_batch",
    category="database",
    description="Extract, read back, confirm, and atomically save one or more farm expenses with duplicate prevention.",
    parameters=[
        ParameterSchema(name="entries", type="array", description="List of extracted expense dicts", required=False, default=[]),
        ParameterSchema(name="ambiguous", type="array", description="Ambiguous clauses needing clarification", required=False, default=[]),
        ParameterSchema(name="confirmed", type="boolean", description="Confirmation flag", required=False, default=False),
    ],
    handler=record_expenses_batch,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="query_expenses",
    category="database",
    description="Search and filter farm expenses by crop, category, item keyword, or date range and render expense tables & category summaries.",
    parameters=[
        ParameterSchema(name="crop", type="string", description="Filter by crop", required=False, default=None),
        ParameterSchema(name="category", type="string", description="Filter by category", required=False, default=None),
        ParameterSchema(name="item_query", type="string", description="Search item keyword", required=False, default=None),
        ParameterSchema(name="date_from", type="string", description="Start date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="date_to", type="string", description="End date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="limit", type="integer", description="Max rows", required=False, default=25),
    ],
    handler=query_expenses,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="correct_expense",
    category="database",
    description="Correct/update an existing expense's amount, item, category, crop, or date with undo support.",
    parameters=[
        ParameterSchema(name="expense_id", type="integer", description="Target expense ID", required=False, default=None),
        ParameterSchema(name="item_match", type="string", description="Item or category name to locate latest match", required=False, default=None),
        ParameterSchema(name="amount", type="number", description="New amount", required=False, default=None),
        ParameterSchema(name="item", type="string", description="New item label", required=False, default=None),
        ParameterSchema(name="category", type="string", description="New category", required=False, default=None),
        ParameterSchema(name="crop", type="string", description="New crop", required=False, default=None),
        ParameterSchema(name="transaction_date", type="string", description="New date YYYY-MM-DD", required=False, default=None),
    ],
    handler=correct_expense,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="delete_expense",
    category="database",
    description="Delete an expense entry by ID, item name, or most recent entry (supports undo).",
    parameters=[
        ParameterSchema(name="expense_id", type="integer", description="Target expense ID", required=False, default=None),
        ParameterSchema(name="item_match", type="string", description="Item or category name to delete", required=False, default=None),
    ],
    handler=delete_expense,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="undo_bookkeeping",
    category="database",
    description="Undo the most recent bookkeeping insert, edit, or deletion.",
    parameters=[],
    handler=undo_bookkeeping,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="get_financial_summary",
    category="database",
    description="Get financial report of farm income, expenses, category breakdown, and net profit.",
    parameters=[
        ParameterSchema(name="days", type="integer", description="Number of past days", required=False, default=30),
    ],
    handler=get_financial_summary,
    ui_card_type="financial_summary",
    requires_confirmation=False,
)

registry.register(
    name="log_farm_activity",
    category="database",
    description="Log an agricultural activity in the farm diary.",
    parameters=[
        ParameterSchema(
            name="activity",
            type="string",
            description="Description of the activity performed",
            required=True,
            clarification_prompt_ta="என்ன பணி செய்தீர்கள் என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify the activity performed.",
        ),
        ParameterSchema(name="crop", type="string", description="Target crop", required=False, default=None),
        ParameterSchema(name="details", type="string", description="Additional notes", required=False, default=None),
    ],
    handler=log_farm_activity,
    ui_card_type="farm_activity",
    requires_confirmation=False,
)

registry.register(
    name="get_farm_activities",
    category="database",
    description="Retrieve recent activity records from the farm diary.",
    parameters=[
        ParameterSchema(name="limit", type="integer", description="Number of recent records", required=False, default=5),
    ],
    handler=get_farm_activities,
    ui_card_type="farm_activity_list",
    requires_confirmation=False,
)

registry.register(
    name="record_sale",
    category="database",
    description="Record a farm crop sale with quantity, unit price, buyer, date, received payment, and outstanding balance. Requires confirmation.",
    parameters=[
        ParameterSchema(name="crop", type="string", description="Sold crop name", required=False, default=None),
        ParameterSchema(name="quantity_value", type="number", description="Quantity number", required=False, default=1.0),
        ParameterSchema(name="quantity_unit", type="string", description="Quantity unit", required=False, default="units"),
        ParameterSchema(name="unit_price", type="number", description="Price per unit", required=False, default=None),
        ParameterSchema(name="total_amount", type="number", description="Total sale amount", required=False, default=None),
        ParameterSchema(name="received_amount", type="number", description="Payment received", required=False, default=None),
        ParameterSchema(name="buyer", type="string", description="Buyer or trader name", required=False, default="General Buyer"),
        ParameterSchema(name="sale_date", type="string", description="Date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="notes", type="string", description="Additional notes", required=False, default=None),
        ParameterSchema(name="confirmed", type="boolean", description="Confirmation flag", required=False, default=False),
    ],
    handler=record_sale,
    ui_card_type="revenue_ledger",
    requires_confirmation=False,
)

registry.register(
    name="record_sale_payment",
    category="database",
    description="Record a partial or final payment received towards an open/unpaid farm sale.",
    parameters=[
        ParameterSchema(name="payment_amount", type="number", description="Amount received in INR", required=True),
        ParameterSchema(name="sale_id", type="integer", description="Sale ID", required=False, default=None),
        ParameterSchema(name="buyer", type="string", description="Buyer name", required=False, default=None),
        ParameterSchema(name="crop", type="string", description="Crop name", required=False, default=None),
        ParameterSchema(name="payment_date", type="string", description="Payment date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="notes", type="string", description="Notes", required=False, default=None),
    ],
    handler=record_sale_payment,
    ui_card_type="revenue_ledger",
    requires_confirmation=False,
)

registry.register(
    name="correct_sale",
    category="database",
    description="Correct an existing sale's quantity, unit price, total, received amount, buyer, or date.",
    parameters=[
        ParameterSchema(name="sale_id", type="integer", description="Sale ID", required=False, default=None),
        ParameterSchema(name="buyer_match", type="string", description="Buyer name match", required=False, default=None),
        ParameterSchema(name="crop_match", type="string", description="Crop name match", required=False, default=None),
        ParameterSchema(name="quantity_value", type="number", description="New quantity", required=False, default=None),
        ParameterSchema(name="unit_price", type="number", description="New unit price", required=False, default=None),
        ParameterSchema(name="total_amount", type="number", description="New total amount", required=False, default=None),
        ParameterSchema(name="received_amount", type="number", description="New received payment", required=False, default=None),
        ParameterSchema(name="buyer", type="string", description="New buyer name", required=False, default=None),
        ParameterSchema(name="sale_date", type="string", description="New sale date", required=False, default=None),
    ],
    handler=correct_sale,
    ui_card_type="revenue_ledger",
    requires_confirmation=False,
)

registry.register(
    name="query_sales_revenue",
    category="database",
    description="Query historical farm sales, unpaid/partial sales, buyer balances, and revenue summaries.",
    parameters=[
        ParameterSchema(name="crop", type="string", description="Filter by crop", required=False, default=None),
        ParameterSchema(name="buyer", type="string", description="Filter by buyer", required=False, default=None),
        ParameterSchema(name="date_from", type="string", description="Start date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="date_to", type="string", description="End date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="payment_status_filter", type="string", description="'unpaid_or_partial', 'paid', 'partial', 'unpaid'", required=False, default=None),
        ParameterSchema(name="limit", type="integer", description="Max rows", required=False, default=25),
    ],
    handler=query_sales_revenue,
    ui_card_type="revenue_ledger",
    requires_confirmation=False,
)

registry.register(
    name="record_household_expense",
    category="database",
    description="Record a household/family expense isolated from farm accounts. Requires confirmation.",
    parameters=[
        ParameterSchema(name="item", type="string", description="Household expense item", required=True),
        ParameterSchema(name="amount", type="number", description="Amount in INR", required=True),
        ParameterSchema(name="category", type="string", description="Category", required=False, default="household"),
        ParameterSchema(name="transaction_date", type="string", description="Date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="confirmed", type="boolean", description="Confirmation flag", required=False, default=False),
    ],
    handler=record_household_expense,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)

registry.register(
    name="query_household_finances",
    category="database",
    description="View household/family expenses separate from farm finances.",
    parameters=[
        ParameterSchema(name="limit", type="integer", description="Max rows", required=False, default=20),
    ],
    handler=query_household_finances,
    ui_card_type="expense_ledger",
    requires_confirmation=False,
)
