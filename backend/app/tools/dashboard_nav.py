"""
Dashboard View Navigation, Voice Filter/Date-Range Resolution & Snapshot Builder.

Maps validated backend tool results to contextual dashboard views and builds
deterministic, strictly source-grounded snapshots from SQLite & attributed datasets.
"""

from datetime import date, timedelta
from typing import Optional, Dict, Any, List
import logging

from .. import db
from ..rag.corpus import AGRICULTURAL_ADVISORY_CORPUS
from .registry import registry, ToolExecutionResult, ParameterSchema
from .market_data import load_attributed_snapshot, _filter_snapshot_records, _match_crop_meta, get_data_gov_api_key

logger = logging.getLogger("vivasayi.tools.dashboard_nav")

DASHBOARD_VIEWS = (
    "overview",
    "advisory",
    "weather",
    "market",
    "expenses",
    "revenue",
    "profit",
)

VIEW_LABELS: Dict[str, Dict[str, str]] = {
    "overview": {"en": "Farm Overview", "ta": "பண்ணை முகப்பு"},
    "advisory": {"en": "Crop Advisory", "ta": "பயிர் ஆலோசனை"},
    "weather": {"en": "Weather Forecast", "ta": "வானிலை"},
    "market": {"en": "Mandi Market", "ta": "சந்தை விலை"},
    "expenses": {"en": "Expenses Ledger", "ta": "செலவு கணக்கு"},
    "revenue": {"en": "Revenue & Sales", "ta": "விற்பனை & வருவாய்"},
    "profit": {"en": "Profit & Loss", "ta": "லாப நஷ்டம்"},
}

TOOL_TO_VIEW_MAP: Dict[str, str] = {
    "get_farm_memory": "overview",
    "update_farm_memory": "overview",
    "delete_farm_memory": "overview",
    "log_farm_activity": "overview",
    "get_farm_activities": "overview",
    "get_financial_summary": "overview",
    "get_crop_advisory": "advisory",
    "get_crop_info": "advisory",
    "calculate_fertilizer": "advisory",
    "calculate_yield_estimate": "advisory",
    "calculate_water_requirement": "advisory",
    "get_weather": "weather",
    "get_market_prices": "market",
    "record_financial_transaction": "expenses",
    "record_expenses_batch": "expenses",
    "query_expenses": "expenses",
    "correct_expense": "expenses",
    "delete_expense": "expenses",
    "undo_bookkeeping": "expenses",
    "record_household_expense": "expenses",
    "query_household_finances": "expenses",
    "record_sale": "revenue",
    "record_sale_payment": "revenue",
    "correct_sale": "revenue",
    "query_sales_revenue": "revenue",
    "analyze_farm_profit": "profit",
}


def resolve_view_for_tool(
    tool_name: Optional[str],
    tool_data: Optional[Dict[str, Any]] = None,
    fallback_view: str = "overview",
) -> str:
    """Determine which dashboard view should automatically focus for a tool execution."""
    if not tool_name:
        return fallback_view if fallback_view in DASHBOARD_VIEWS else "overview"

    if tool_name == "navigate_dashboard" and isinstance(tool_data, dict):
        v = str(tool_data.get("view") or "").lower().strip()
        if v in DASHBOARD_VIEWS:
            return v

    mapped = TOOL_TO_VIEW_MAP.get(tool_name)
    if mapped:
        return mapped
    return fallback_view if fallback_view in DASHBOARD_VIEWS else "overview"


def resolve_date_range(
    date_range: Optional[str] = None,
    days: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Normalize voice or UI date range selections into explicit ISO date bounds.
    Supported keys: today, 7d, 30d, 90d, all.
    """
    today = date.today()
    key = (date_range or "").strip().lower()

    if days is not None and not key:
        if days <= 1:
            key = "today"
        elif days <= 7:
            key = "7d"
        elif days <= 31:
            key = "30d"
        elif days <= 95:
            key = "90d"
        else:
            key = "all"

    if key in ("today", "1d", "இன்று", "இன்றைய"):
        d_iso = today.isoformat()
        return {
            "date_range": "today",
            "days": 1,
            "date_from": d_iso,
            "date_to": d_iso,
            "label_en": "Today",
            "label_ta": "இன்று",
        }
    if key in ("7d", "week", "this_week", "last_7_days", "வார", "7 நாட்கள்", "இந்த வாரம்"):
        return {
            "date_range": "7d",
            "days": 7,
            "date_from": (today - timedelta(days=7)).isoformat(),
            "date_to": today.isoformat(),
            "label_en": "Last 7 Days",
            "label_ta": "கடந்த 7 நாட்கள்",
        }
    if key in ("90d", "quarter", "season", "last_90_days", "காலாண்டு", "90 நாட்கள்", "பருவம்"):
        return {
            "date_range": "90d",
            "days": 90,
            "date_from": (today - timedelta(days=90)).isoformat(),
            "date_to": today.isoformat(),
            "label_en": "Last 90 Days",
            "label_ta": "கடந்த 90 நாட்கள்",
        }
    if key in ("all", "all_time", "lifetime", "முழு", "அனைத்தும்", "எல்லா"):
        return {
            "date_range": "all",
            "days": None,
            "date_from": None,
            "date_to": None,
            "label_en": "All Time",
            "label_ta": "அனைத்து நாட்களும்",
        }

    # Default: Last 30 days
    return {
        "date_range": "30d",
        "days": 30,
        "date_from": (today - timedelta(days=30)).isoformat(),
        "date_to": today.isoformat(),
        "label_en": "Last 30 Days",
        "label_ta": "கடந்த 30 நாட்கள்",
    }


def _get_verified_advisory_catalog(crop: Optional[str] = None) -> List[Dict[str, Any]]:
    """List verified RAG knowledge topics from TNAU & Tamil Agri Dataset without fabricating advice."""
    target = (crop or "").strip().lower()
    items: List[Dict[str, Any]] = []
    for doc in AGRICULTURAL_ADVISORY_CORPUS:
        doc_crop = (doc.get("crop") or "").lower()
        if target and target not in doc_crop and doc_crop not in target:
            continue
        items.append(
            {
                "id": doc["id"],
                "crop": doc["crop"],
                "crop_ta": doc.get("crop_ta", doc["crop"]),
                "condition_name": doc["condition_name"],
                "condition_name_ta": doc.get("condition_name_ta", doc["condition_name"]),
                "growth_stages": doc.get("growth_stages", []),
                "growth_stages_ta": doc.get("growth_stages_ta", []),
                "source_name": doc.get("source_name", "TNAU Agritech Portal"),
                "source_url": doc.get("source_url", "https://agritech.tnau.ac.in/"),
            }
        )
    return items


async def build_dashboard_snapshot(
    date_range: Optional[str] = "30d",
    days: Optional[int] = None,
    crop: Optional[str] = None,
    district: Optional[str] = None,
    category: Optional[str] = None,
    payment_status: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Assemble deterministic, strictly DB/dataset-backed dashboard data for all 7 views.
    Never fabricates missing records, live prices, or weather forecasts.
    """
    from .profit_engine import analyze_farm_profit

    dr = resolve_date_range(date_range=date_range, days=days)
    date_from = dr["date_from"]
    date_to = dr["date_to"]

    memory = db.get_full_farm_memory()
    profile = memory.get("profile") or {}
    effective_district = district or profile.get("location_name") or profile.get("district")

    expenses = db.query_expenses(
        crop=crop,
        category=category,
        date_from=date_from,
        date_to=date_to,
        tx_type="expense",
        ledger_scope="farm",
        limit=50,
    )

    revenue = db.query_sales_revenue(
        crop=crop,
        date_from=date_from,
        date_to=date_to,
        payment_status_filter=payment_status,
        limit=50,
    )

    profit_res = await analyze_farm_profit(
        crop=crop,
        date_from=date_from,
        date_to=date_to,
        market_location=effective_district,
        chart_focus="overview",
    )
    profit_data = profit_res.data if getattr(profit_res, "success", False) else {}

    # Cached weather (only if already fetched for location; never invented)
    cached_weather = None
    if effective_district:
        cached = db.get_weather_cache(effective_district)
        if cached:
            raw_w = cached.get("data") or {}
            curr = raw_w.get("current") or {}
            daily = raw_w.get("daily") or {}
            rain_probs = daily.get("precipitation_probability_max") or []
            cached_weather = {
                "location_name": cached.get("resolved_name"),
                "location_name_ta": cached.get("resolved_name_ta"),
                "district": cached.get("district"),
                "temperature_c": curr.get("temperature_2m"),
                "humidity_pct": curr.get("relative_humidity_2m"),
                "wind_kmh": curr.get("wind_speed_10m"),
                "rain_probability_pct": rain_probs[0] if rain_probs else None,
                "is_stale": cached.get("is_stale", False),
                "age_minutes": cached.get("age_minutes"),
                "cached_at": cached.get("cached_at"),
            }

    # Market prices (live cache if present or attributed dated dataset with Key status)
    data_gov_key = get_data_gov_api_key()
    market_summary: Dict[str, Any] = {
        "key_status": "configured" if data_gov_key else "Key not set",
        "is_live": False,
        "records": [],
        "source": "AGMARKNET / Tamil Nadu Daily Snapshot",
        "dataset_date": None,
    }
    try:
        snapshot_meta = load_attributed_snapshot()
        raw_records = snapshot_meta.get("records", [])
        meta = snapshot_meta.get("metadata") or {}
        crop_meta = _match_crop_meta(crop) if crop else None
        filtered_records = _filter_snapshot_records(
            raw_records,
            crop_meta=crop_meta,
            district=district,
            market=None,
        )
        market_summary["records"] = filtered_records[:25]
        market_summary["dataset_date"] = meta.get("dataset_date") or snapshot_meta.get("dataset_date")
        market_summary["attribution"] = meta.get("source_name") or snapshot_meta.get("attribution")
    except Exception as exc:
        logger.warning(f"Failed loading snapshot for dashboard: {exc}")

    return {
        "filters": {
            "date_range": dr["date_range"],
            "days": dr["days"],
            "date_from": date_from,
            "date_to": date_to,
            "date_label_en": dr["label_en"],
            "date_label_ta": dr["label_ta"],
            "crop": crop,
            "district": district,
            "category": category,
            "payment_status": payment_status,
        },
        "memory": memory,
        "expenses": expenses,
        "revenue": revenue,
        "profit": profit_data,
        "weather": cached_weather,
        "market": market_summary,
        "advisory_topics": _get_verified_advisory_catalog(crop=crop),
        "recent_interactions": db.get_recent_interactions(limit=8),
    }


async def navigate_dashboard(
    view: str = "overview",
    crop: Optional[str] = None,
    district: Optional[str] = None,
    date_range: Optional[str] = None,
    days: Optional[int] = None,
    category: Optional[str] = None,
    payment_status: Optional[str] = None,
    clear_filters: bool = False,
) -> Any:
    """
    Voice-activated navigation and contextual filter/date-range controller.
    Automatically loads validated backend data for the requested dashboard view.
    """
    target_view = (view or "overview").strip().lower()
    if target_view not in DASHBOARD_VIEWS:
        return ToolExecutionResult(
            tool_name="navigate_dashboard",
            category="navigation",
            success=False,
            status="needs_clarification",
            spoken_text_ta="முகப்பு, பயிர் ஆலோசனை, வானிலை, சந்தை, செலவுகள், வருவாய் அல்லது லாபம் ஆகியவற்றில் எதை திறக்க வேண்டும்?",
            spoken_text_en="Which view would you like to open: overview, crop advisory, weather, market, expenses, revenue, or profit?",
        )

    if clear_filters:
        crop = None
        district = None
        category = None
        payment_status = None
        date_range = "30d"
        days = 30

    dr = resolve_date_range(date_range=date_range, days=days)
    active_filters = {
        "view": target_view,
        "crop": crop,
        "district": district,
        "category": category,
        "payment_status": payment_status,
        "date_range": dr["date_range"],
        "days": dr["days"],
        "date_from": dr["date_from"],
        "date_to": dr["date_to"],
        "date_label_en": dr["label_en"],
        "date_label_ta": dr["label_ta"],
    }

    # Fetch contextual backend card uniformly via ToolRegistry
    memory = db.get_full_farm_memory()
    prof = memory.get("profile") or {}
    saved_loc = district or prof.get("location_name") or prof.get("district")

    delegated_res: Optional[ToolExecutionResult] = None
    view_dispatch = {
        "expenses": ("query_expenses", {
            "crop": crop,
            "category": category,
            "date_from": dr["date_from"],
            "date_to": dr["date_to"],
        }),
        "revenue": ("query_sales_revenue", {
            "crop": crop,
            "date_from": dr["date_from"],
            "date_to": dr["date_to"],
            "payment_status_filter": payment_status,
        }),
        "profit": ("analyze_farm_profit", {
            "crop": crop,
            "date_from": dr["date_from"],
            "date_to": dr["date_to"],
            "market_location": saved_loc,
        }),
        "market": ("get_market_prices", {
            "crop": crop or "paddy",
            "district": district,
        }),
        "overview": ("get_farm_memory", {
            "crop": crop,
        }),
    }

    if target_view == "weather" and saved_loc:
        delegated_res = await registry.execute("get_weather", {"location": saved_loc}, language="en")
    elif target_view in view_dispatch:
        d_tool, d_args = view_dispatch[target_view]
        clean_args = {k: v for k, v in d_args.items() if v is not None}
        delegated_res = await registry.execute(d_tool, clean_args, language="en")

    label_en = VIEW_LABELS[target_view]["en"]
    label_ta = VIEW_LABELS[target_view]["ta"]
    filter_parts_en: List[str] = [dr["label_en"]] if target_view in ("expenses", "revenue", "profit") else []
    filter_parts_ta: List[str] = [dr["label_ta"]] if target_view in ("expenses", "revenue", "profit") else []
    if crop:
        filter_parts_en.append(f"crop: {crop}")
        filter_parts_ta.append(f"பயிர்: {crop}")
    if district:
        filter_parts_en.append(f"district: {district}")
        filter_parts_ta.append(f"மாவட்டம்: {district}")
    if payment_status == "unpaid_or_partial":
        filter_parts_en.append("unpaid only")
        filter_parts_ta.append("பாக்கி உள்ளவை மட்டும்")

    suffix_en = f" ({', '.join(filter_parts_en)})" if filter_parts_en else ""
    suffix_ta = f" ({', '.join(filter_parts_ta)})" if filter_parts_ta else ""

    if target_view == "advisory":
        topics = _get_verified_advisory_catalog(crop=crop)
        ui_card = {
            "type": "advisory_catalog",
            "title": "பயிர் ஆலோசனை & கருவிகள் (Crop Advisory Center)",
            "badge": f"{len(topics)} VERIFIED GUIDES",
            "data": {
                "crop": crop,
                "topics": topics,
                "sources": [
                    {"name": "TNAU Agritech Portal", "url": "https://agritech.tnau.ac.in/"},
                    {"name": "Tamil Agri Advisory Dataset", "url": "https://github.com/VinodAnbalagan/tamil-agri-dataset-"},
                ],
            },
        }
        spoken_ta = f"பயிர் ஆலோசனை பக்கம் திறக்கப்பட்டது{suffix_ta}. உங்கள் பயிர், ஊர் மற்றும் வளர்ச்சி நிலையைச் சொல்லி ஆலோசனை அல்லது உர அளவைக் கேட்கலாம்."
        spoken_en = f"Opened Crop Advisory view{suffix_en}. Ask about pests, diseases, fertilizer, or water by stating your crop, location, and growth stage."
    else:
        ui_card = delegated_res.ui_card if delegated_res else None
        extra_ta = delegated_res.spoken_text_ta if delegated_res else ""
        extra_en = delegated_res.spoken_text_en if delegated_res else ""
        spoken_ta = f"{label_ta} பக்கம் திறக்கப்பட்டது{suffix_ta}. {extra_ta}".strip()
        spoken_en = f"Showing {label_en}{suffix_en}. {extra_en}".strip()

    return ToolExecutionResult(
        tool_name="navigate_dashboard",
        category="navigation",
        success=True,
        status="success",
        data={
            "view": target_view,
            "active_filters": active_filters,
            "delegated_data": delegated_res.data if delegated_res else None,
        },
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card=ui_card,
    )


registry.register(
    name="navigate_dashboard",
    category="navigation",
    description="Navigate between dashboard views (overview, advisory, weather, market, expenses, revenue, profit) and apply voice-controlled crop, district, category, payment status, or date range filters.",
    parameters=[
        ParameterSchema(
            name="view",
            type="string",
            description="Target dashboard view: overview, advisory, weather, market, expenses, revenue, profit",
            required=False,
            default="overview",
        ),
        ParameterSchema(name="crop", type="string", description="Optional crop filter", required=False, default=None),
        ParameterSchema(name="district", type="string", description="Optional district/location filter", required=False, default=None),
        ParameterSchema(name="date_range", type="string", description="Optional date range: today, 7d, 30d, 90d, all", required=False, default=None),
        ParameterSchema(name="days", type="number", description="Optional rolling day count filter", required=False, default=None),
        ParameterSchema(name="category", type="string", description="Optional expense category filter", required=False, default=None),
        ParameterSchema(name="payment_status", type="string", description="Optional payment status filter (e.g., unpaid_or_partial, paid)", required=False, default=None),
        ParameterSchema(name="clear_filters", type="boolean", description="Reset active filters when true", required=False, default=False),
    ],
    handler=navigate_dashboard,
    ui_card_type="dashboard_nav",
    requires_confirmation=False,
)
