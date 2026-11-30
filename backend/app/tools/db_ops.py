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
) -> Dict[str, Any]:
    """Execute confirmed financial transaction write to SQLite database."""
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
    """Retrieve financial performance summary and category totals from SQLite."""
    summary = db.get_financial_summary(days=days)
    sales = summary.get("total_sales", 0.0)
    expenses = summary.get("total_expenses", 0.0)
    profit = summary.get("net_profit", 0.0)

    spoken_ta = f"கடந்த {days} நாட்களில் மொத்த விற்பனை ₹{int(round(sales)):,}, மொத்த செலவு ₹{int(round(expenses)):,}. நிகர லாபம் ₹{int(round(profit)):,}."
    spoken_en = f"In the past {days} days, total sales are ₹{int(round(sales)):,}, expenses ₹{int(round(expenses)):,}, with net profit of ₹{int(round(profit)):,}."

    return {
        "card_title": f"பண்ணை கணக்கு சுருக்கம் ({days} Days Financial Summary)",
        "card_badge": "FINANCIAL SUMMARY",
        "card_data": {
            "total_sales": sales,
            "total_expenses": expenses,
            "net_profit": profit,
            "transaction_count": summary.get("transaction_count", 0),
            "recent_transactions": summary.get("recent_transactions", []),
            "category_summary": summary.get("category_summary", []),
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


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
