import logging
from typing import Dict, Any, Optional
from .. import db
from .registry import registry, ParameterSchema

logger = logging.getLogger("vivasayi.tools.db_ops")


def record_financial_transaction(
    tx_type: str,
    amount: float,
    category: str = "general",
    crop: Optional[str] = None,
    quantity: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute confirmed financial transaction write to SQLite database."""
    res = db.record_transaction(
        tx_type=tx_type,
        amount=amount,
        category=category,
        crop=crop,
        quantity=quantity,
        notes=notes,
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
            "amount": res["amount"],
            "crop": crop,
            "quantity": quantity,
            "notes": notes,
            "timestamp": res["timestamp"],
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
        "raw": res,
    }


def get_financial_summary(days: int = 30) -> Dict[str, Any]:
    """Retrieve financial performance summary from SQLite."""
    summary = db.get_financial_summary(days=days)
    sales = summary.get("total_sales", 0.0)
    expenses = summary.get("total_expenses", 0.0)
    profit = summary.get("net_profit", 0.0)

    spoken_ta = f"கடந்த {days} நாட்களில் மொத்த விற்பனை ₹{int(sales):,}, மொத்த செலவு ₹{int(expenses):,}. நிகர லாபம் ₹{int(profit):,}."
    spoken_en = f"In the past {days} days, total sales are ₹{int(sales):,}, expenses ₹{int(expenses):,}, with net profit of ₹{int(profit):,}."

    return {
        "card_title": f"பண்ணை கணக்கு சுருக்கம் ({days} Days Financial Summary)",
        "card_badge": "FINANCIAL SUMMARY",
        "card_data": {
            "total_sales": sales,
            "total_expenses": expenses,
            "net_profit": profit,
            "transaction_count": summary.get("transaction_count", 0),
            "recent_transactions": summary.get("recent_transactions", []),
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
    description="Record a financial expense or crop sale in farm accounts. Requires farmer confirmation before write.",
    parameters=[
        ParameterSchema(
            name="tx_type",
            type="string",
            description="Type of transaction: 'expense' (fertilizer, seeds, labor) or 'sale' (crop harvest sold)",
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
            description="Crop name associated with this transaction (e.g. paddy, tomato)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="quantity",
            type="string",
            description="Quantity and unit (e.g. '10 bags', '50 kg', '2 quintals')",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="notes",
            type="string",
            description="Additional notes or buyer/seller details",
            required=False,
            default=None,
        ),
    ],
    handler=record_financial_transaction,
    ui_card_type="financial_transaction",
    requires_confirmation=True,  # Mandatory financial write confirmation gate!
)

registry.register(
    name="get_financial_summary",
    category="database",
    description="Get financial report of farm income, expenses and net profit over recent days.",
    parameters=[
        ParameterSchema(
            name="days",
            type="integer",
            description="Number of past days to analyze (default: 30)",
            required=False,
            default=30,
        )
    ],
    handler=get_financial_summary,
    ui_card_type="financial_summary",
    requires_confirmation=False,
)

registry.register(
    name="log_farm_activity",
    category="database",
    description="Log an agricultural activity (sowing, weeding, spraying, irrigation, harvest) in the farm diary.",
    parameters=[
        ParameterSchema(
            name="activity",
            type="string",
            description="Description of the activity performed (e.g. 'Sprayed neem oil', 'Weeding completed')",
            required=True,
            clarification_prompt_ta="என்ன பணி செய்தீர்கள் என்று சொல்லுங்கள் (எ.கா. மருந்து தெளிப்பு, களையெடுத்தல்).",
            clarification_prompt_en="Please specify the activity performed (e.g. spraying, weeding).",
        ),
        ParameterSchema(
            name="crop",
            type="string",
            description="Target crop (e.g. paddy, tomato)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="details",
            type="string",
            description="Any additional dosage, labor or field notes",
            required=False,
            default=None,
        ),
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
        ParameterSchema(
            name="limit",
            type="integer",
            description="Number of recent records to retrieve",
            required=False,
            default=5,
        )
    ],
    handler=get_farm_activities,
    ui_card_type="farm_activity_list",
    requires_confirmation=False,
)
