import logging
from typing import Dict, Any, Optional, List
from .. import db
from .registry import registry, ParameterSchema, ToolExecutionResult
from .market_data import get_market_prices
from .calculations import TNAU_FERTILIZER_DATABASE, _normalize_crop_name

logger = logging.getLogger("vivasayi.tools.profit_engine")

BAG_WEIGHT_QUINTALS = 0.75     # Standard 75 kg Tamil Nadu grain bag
CRATE_WEIGHT_QUINTALS = 0.15   # Standard 15 kg tomato crate
BUNCH_WEIGHT_QUINTALS = 0.15   # Typical 15 kg banana bunch


def convert_to_quintals(quantity_value: float, quantity_unit: str) -> float:
    """Deterministically convert agricultural units into Quintals (100 kg)."""
    u = (quantity_unit or "quintals").strip().lower()
    val = float(quantity_value or 0.0)
    if any(k in u for k in ["quintal", "qtl", "குவிண்டால்"]):
        return round(val, 4)
    if any(k in u for k in ["kg", "kilo", "கிலோ"]):
        return round(val / 100.0, 4)
    if any(k in u for k in ["ton", "tonne", "டன்"]):
        return round(val * 10.0, 4)
    if any(k in u for k in ["bag", "மூட்டை"]):
        return round(val * BAG_WEIGHT_QUINTALS, 4)
    if any(k in u for k in ["crate", "பெட்டி"]):
        return round(val * CRATE_WEIGHT_QUINTALS, 4)
    if any(k in u for k in ["bunch", "தார்"]):
        return round(val * BUNCH_WEIGHT_QUINTALS, 4)
    return round(val, 4)


def _estimate_quintals_from_acreage(crop_key: str, acreage: float) -> Optional[Dict[str, Any]]:
    """Estimate expected harvest in quintals from TNAU yield benchmarks (explicitly a projection)."""
    c_norm = _normalize_crop_name(crop_key)
    info = TNAU_FERTILIZER_DATABASE.get(c_norm)
    if not info:
        return None
    acres = float(acreage)
    if "yield_per_acre_bags" in info:
        bags = round(info["yield_per_acre_bags"] * acres, 1)
        return {"quintals": round(bags * BAG_WEIGHT_QUINTALS, 2), "display": f"{bags} bags (~{round(bags * BAG_WEIGHT_QUINTALS, 1)} qtl)"}
    if "yield_per_acre_tons" in info:
        tons = round(info["yield_per_acre_tons"] * acres, 2)
        return {"quintals": round(tons * 10.0, 2), "display": f"{tons} tons ({round(tons * 10.0, 1)} qtl)"}
    if "yield_per_acre_quintals" in info:
        qtl = round(info["yield_per_acre_quintals"] * acres, 2)
        return {"quintals": qtl, "display": f"{qtl} quintals"}
    if "yield_per_acre_bunches" in info:
        bunches = round(info["yield_per_acre_bunches"] * acres, 0)
        return {"quintals": round(bunches * BUNCH_WEIGHT_QUINTALS, 2), "display": f"{int(bunches)} bunches"}
    return None


async def analyze_farm_profit(
    crop: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    projected_qty_value: Optional[float] = None,
    projected_qty_unit: str = "quintals",
    projected_acreage: Optional[float] = None,
    market_location: Optional[str] = None,
    chart_focus: str = "overview",
) -> Any:
    """
    Deterministic Profit Engine connecting Farm Expenses, Sales Revenue & Cash Flow,
    and AGMARKNET Market Intelligence.
    - Strictly keeps farm finances isolated from household finances.
    - Distinguishes realized cash inflow, booked receivables, and projected market proceeds.
    - Never lets the LLM calculate financial totals or invent missing costs.
    """
    target_crop = crop.lower().strip() if crop else None

    # 1. Pull Realized Farm Expenses (strictly ledger_scope='farm')
    exp_res = db.query_expenses(
        crop=None,
        date_from=date_from,
        date_to=date_to,
        tx_type="expense",
        ledger_scope="farm",
        limit=1000,
    )
    expense_rows = exp_res.get("rows", [])

    # 2. Pull Realized Sales from sales_records (strictly ledger_scope='farm')
    sales_res = db.query_sales_revenue(
        crop=None,
        date_from=date_from,
        date_to=date_to,
        limit=1000,
    )
    sales_rows = sales_res.get("rows", [])

    # Also pull any legacy lump-sum farm sales in financial_transactions
    legacy_sales_res = db.query_expenses(
        crop=None,
        date_from=date_from,
        date_to=date_to,
        tx_type="sale",
        ledger_scope="farm",
        limit=1000,
    )
    legacy_sales_rows = legacy_sales_res.get("rows", [])

    # 3. Aggregate deterministically by crop
    crop_buckets: Dict[str, Dict[str, Any]] = {}

    def _ensure_bucket(ckey: str):
        if ckey not in crop_buckets:
            crop_buckets[ckey] = {
                "crop": ckey,
                "expenses": 0.0,
                "booked_revenue": 0.0,
                "realized_cash_received": 0.0,
                "outstanding_balance": 0.0,
                "sold_quintals": 0.0,
                "sold_units": 0.0,
                "sold_unit_labels": set(),
                "expense_count": 0,
                "sale_count": 0,
            }

    for er in expense_rows:
        ckey = (er.get("crop") or "unallocated").lower().strip()
        _ensure_bucket(ckey)
        amt = float(er.get("amount", 0.0))
        crop_buckets[ckey]["expenses"] = round(crop_buckets[ckey]["expenses"] + amt, 2)
        crop_buckets[ckey]["expense_count"] += 1

    for sr in sales_rows:
        ckey = (sr.get("crop") or "unallocated").lower().strip()
        _ensure_bucket(ckey)
        tot = float(sr.get("total_amount", 0.0))
        rec = float(sr.get("received_amount", 0.0))
        bal = float(sr.get("outstanding_balance", 0.0))
        qv = float(sr.get("quantity_value", 0.0))
        qu = sr.get("quantity_unit", "units")

        b = crop_buckets[ckey]
        b["booked_revenue"] = round(b["booked_revenue"] + tot, 2)
        b["realized_cash_received"] = round(b["realized_cash_received"] + rec, 2)
        b["outstanding_balance"] = round(b["outstanding_balance"] + bal, 2)
        b["sold_quintals"] = round(b["sold_quintals"] + convert_to_quintals(qv, qu), 4)
        b["sold_units"] = round(b["sold_units"] + qv, 2)
        b["sold_unit_labels"].add(qu)
        b["sale_count"] += 1

    for lr in legacy_sales_rows:
        ckey = (lr.get("crop") or "unallocated").lower().strip()
        _ensure_bucket(ckey)
        amt = float(lr.get("amount", 0.0))
        b = crop_buckets[ckey]
        b["booked_revenue"] = round(b["booked_revenue"] + amt, 2)
        b["realized_cash_received"] = round(b["realized_cash_received"] + amt, 2)
        b["sale_count"] += 1

    if target_crop and target_crop not in crop_buckets:
        _ensure_bucket(target_crop)

    # 4. Compute per-crop P&L, Margin, Cash Flow & Break-Even Price
    crop_rows: List[Dict[str, Any]] = []
    missing_cost_crops: List[str] = []

    for ckey, b in crop_buckets.items():
        if target_crop and ckey != target_crop:
            continue

        exp = b["expenses"]
        rev = b["booked_revenue"]
        rec = b["realized_cash_received"]
        bal = b["outstanding_balance"]

        booked_profit = round(rev - exp, 2)
        cash_flow = round(rec - exp, 2)
        margin_pct = round((booked_profit / rev) * 100.0, 1) if rev > 0 else None

        be_qtl = round(exp / b["sold_quintals"], 2) if (exp > 0 and b["sold_quintals"] > 0) else None
        be_kg = round(be_qtl / 100.0, 2) if be_qtl is not None else None
        single_unit = list(b["sold_unit_labels"])[0] if len(b["sold_unit_labels"]) == 1 else "qtl"
        be_unit = round(exp / b["sold_units"], 2) if (exp > 0 and b["sold_units"] > 0 and len(b["sold_unit_labels"]) == 1) else be_qtl

        has_missing_costs = bool(rev > 0 and exp == 0 and ckey != "unallocated")
        if has_missing_costs:
            missing_cost_crops.append(ckey)

        crop_rows.append({
            "crop": ckey,
            "expenses": exp,
            "booked_revenue": rev,
            "realized_cash_received": rec,
            "outstanding_balance": bal,
            "booked_profit": booked_profit,
            "realized_cash_flow": cash_flow,
            "margin_pct": margin_pct,
            "sold_quintals": round(b["sold_quintals"], 2),
            "break_even_per_quintal": be_qtl,
            "break_even_per_kg": be_kg,
            "break_even_per_unit": be_unit,
            "break_even_unit_label": single_unit,
            "has_missing_costs": has_missing_costs,
            "expense_count": b["expense_count"],
            "sale_count": b["sale_count"],
        })

    # Sort named crops by revenue+expenses descending, keeping 'unallocated' last
    crop_rows.sort(key=lambda r: (r["crop"] == "unallocated", -(r["booked_revenue"] + r["expenses"])))

    # 5. Compute Farm-Wide Totals (Backend Arithmetic Only)
    total_expenses = round(sum(r["expenses"] for r in crop_rows), 2)
    total_booked_rev = round(sum(r["booked_revenue"] for r in crop_rows), 2)
    total_cash_rec = round(sum(r["realized_cash_received"] for r in crop_rows), 2)
    total_outstanding = round(sum(r["outstanding_balance"] for r in crop_rows), 2)
    total_booked_profit = round(total_booked_rev - total_expenses, 2)
    total_cash_flow = round(total_cash_rec - total_expenses, 2)
    overall_margin_pct = round((total_booked_profit / total_booked_rev) * 100.0, 1) if total_booked_rev > 0 else None

    unallocated_row = next((r for r in crop_rows if r["crop"] == "unallocated"), None)
    unallocated_expenses = unallocated_row["expenses"] if unallocated_row else 0.0

    # 6. Market-Connected Estimated Selling Proceeds [PROJECTION]
    projection: Optional[Dict[str, Any]] = None
    proj_crop = target_crop
    if not proj_crop and (projected_qty_value is not None or projected_acreage is not None):
        # Use primary crop from existing rows if user didn't repeat crop name
        named = [r for r in crop_rows if r["crop"] != "unallocated"]
        proj_crop = named[0]["crop"] if named else "paddy"

    if proj_crop:
        mkt_res = await get_market_prices(crop=proj_crop, market=market_location)
        mkt_data = mkt_res.get("card_data", {}) if isinstance(mkt_res, dict) else (mkt_res.data.get("card_data", {}) if hasattr(mkt_res, "data") else {})
        mkt_badge = mkt_res.get("card_badge", "AGMARKNET") if isinstance(mkt_res, dict) else "AGMARKNET"
        mkt_qtl = float(mkt_data.get("per_quintal", {}).get("modal") or mkt_data.get("modal_price") or 0.0)
        mkt_kg = float(mkt_data.get("per_kg", {}).get("modal") or round(mkt_qtl / 100.0, 2))

        proj_quintals = 0.0
        proj_qty_desc = None
        if projected_qty_value is not None and projected_qty_value > 0:
            proj_quintals = convert_to_quintals(projected_qty_value, projected_qty_unit)
            proj_qty_desc = f"{int(projected_qty_value) if projected_qty_value == int(projected_qty_value) else projected_qty_value} {projected_qty_unit} ({round(proj_quintals, 2)} qtl)"
        elif projected_acreage is not None and projected_acreage > 0:
            est = _estimate_quintals_from_acreage(proj_crop, projected_acreage)
            if est:
                proj_quintals = est["quintals"]
                proj_qty_desc = f"{est['display']} ({projected_acreage} ac TNAU est.)"

        crop_row = next((r for r in crop_rows if r["crop"] == proj_crop), None)
        c_exp = crop_row["expenses"] if crop_row else 0.0
        c_rev = crop_row["booked_revenue"] if crop_row else 0.0
        c_sold_qtl = crop_row["sold_quintals"] if crop_row else 0.0

        est_proceeds = round(proj_quintals * mkt_qtl, 2) if (proj_quintals > 0 and mkt_qtl > 0) else 0.0
        combined_proj_rev = round(c_rev + est_proceeds, 2)
        combined_proj_profit = round(combined_proj_rev - c_exp, 2)
        combined_qtl = round(c_sold_qtl + proj_quintals, 4)
        proj_break_even_qtl = round(c_exp / combined_qtl, 2) if (c_exp > 0 and combined_qtl > 0) else (crop_row["break_even_per_quintal"] if crop_row else None)
        proj_break_even_kg = round(proj_break_even_qtl / 100.0, 2) if proj_break_even_qtl is not None else None
        market_spread_qtl = round(mkt_qtl - proj_break_even_qtl, 2) if (mkt_qtl > 0 and proj_break_even_qtl is not None) else None

        if proj_quintals > 0 or mkt_qtl > 0:
            projection = {
                "is_projection": True,
                "crop": proj_crop,
                "projected_quantity_quintals": round(proj_quintals, 2),
                "projected_quantity_display": proj_qty_desc,
                "market_name": mkt_data.get("mandi", "AGMARKNET"),
                "market_modal_per_quintal": mkt_qtl,
                "market_modal_per_kg": mkt_kg,
                "market_source_badge": mkt_badge,
                "market_dataset_date": mkt_data.get("dataset_date"),
                "estimated_selling_proceeds": est_proceeds,
                "projected_total_revenue": combined_proj_rev,
                "projected_net_profit": combined_proj_profit,
                "projected_break_even_per_quintal": proj_break_even_qtl,
                "projected_break_even_per_kg": proj_break_even_kg,
                "market_spread_per_quintal": market_spread_qtl,
            }

    # 7. Contextual Chart Specification for Frontend SVG/Bar Renderer
    max_chart_val = max(
        [max(r["expenses"], r["booked_revenue"], abs(r["booked_profit"])) for r in crop_rows] + [1.0]
    )
    charts = {
        "focus": chart_focus,
        "crop_comparison": [
            {
                "crop": r["crop"],
                "expenses": r["expenses"],
                "revenue": r["booked_revenue"],
                "profit": r["booked_profit"],
                "exp_pct": round((r["expenses"] / max_chart_val) * 100, 1),
                "rev_pct": round((r["booked_revenue"] / max_chart_val) * 100, 1),
            }
            for r in crop_rows
        ],
        "cash_flow_breakdown": {
            "realized_cash_received": total_cash_rec,
            "outstanding_receivable": total_outstanding,
            "recorded_expenses": total_expenses,
            "projected_proceeds": projection["estimated_selling_proceeds"] if projection else 0.0,
        },
    }

    # 8. Compose Truthful Bilingual Spoken Summaries
    scope_ta = f"{target_crop} பயிருக்கு" if target_crop else "பண்ணையின் அனைத்து பயிர்களுக்கும்"
    scope_en = f"for {target_crop}" if target_crop else "across all farm crops"
    pl_word_ta = "லாபம்" if total_booked_profit >= 0 else "நஷ்டம்"
    pl_word_en = "profit" if total_booked_profit >= 0 else "loss"
    margin_ta = f" (லாப வரம்பு {overall_margin_pct}%)" if overall_margin_pct is not None else ""
    margin_en = f" ({overall_margin_pct}% margin)" if overall_margin_pct is not None else ""

    cash_ta = f"கையில் உள்ள நிகர பணப்புழக்கம் ₹{int(round(total_cash_flow)):,}, வசூலாக வேண்டிய பாக்கி ₹{int(round(total_outstanding)):,}."
    cash_en = f"Realized net cash flow is ₹{int(round(total_cash_flow)):,}, with ₹{int(round(total_outstanding)):,} outstanding receivable."

    missing_ta = ""
    missing_en = ""
    if missing_cost_crops:
        c_list = ", ".join(missing_cost_crops)
        missing_ta = f" எச்சரிக்கை: {c_list} பயிருக்கு செலவுப் பதிவுகள் இல்லாததால் செலவு ₹0 எனக் காட்டப்பட்டுள்ளது."
        missing_en = f" Note: no recorded expenses found for {c_list}, so costs are not invented."

    proj_ta = ""
    proj_en = ""
    if projection and projection["estimated_selling_proceeds"] > 0:
        proj_ta = (
            f" கணிப்பு (Projection): மீதமுள்ள {projection['projected_quantity_display']} {proj_crop} "
            f"சந்தை விலை குவிண்டாலுக்கு ₹{int(round(projection['market_modal_per_quintal'])):,} வீதம் விற்றால் "
            f"சுமார் ₹{int(round(projection['estimated_selling_proceeds'])):,} வருமானம் கிடைக்கலாம்."
        )
        proj_en = (
            f" Projection (not yet realized): {projection['projected_quantity_display']} at ₹{int(round(projection['market_modal_per_quintal'])):,}/qtl "
            f"is estimated at ₹{int(round(projection['estimated_selling_proceeds'])):,} selling proceeds."
        )
    elif projection and projection.get("projected_break_even_per_quintal") is not None:
        proj_ta = (
            f" சமநிலை விலை (Break-even): குவிண்டாலுக்கு ₹{int(round(projection['projected_break_even_per_quintal'])):,} "
            f"(கிலோ ₹{projection['projected_break_even_per_kg']}); தற்போதைய சந்தை விலை ₹{int(round(projection['market_modal_per_quintal'])):,}/குவிண்டால்."
        )
        proj_en = (
            f" Break-even price is ₹{int(round(projection['projected_break_even_per_quintal'])):,}/qtl "
            f"(₹{projection['projected_break_even_per_kg']}/kg) vs market ₹{int(round(projection['market_modal_per_quintal'])):,}/qtl."
        )

    spoken_ta = (
        f"{scope_ta} உண்மையான கணக்கு: மொத்த செலவு ₹{int(round(total_expenses)):,}, "
        f"விற்பனை வருவாய் ₹{int(round(total_booked_rev)):,} (பெற்றது ₹{int(round(total_cash_rec)):,}). "
        f"நிகர {pl_word_ta} ₹{int(round(abs(total_booked_profit))):,}{margin_ta}. {cash_ta}{missing_ta}{proj_ta}"
    )
    spoken_en = (
        f"Realized farm ledger {scope_en}: recorded expenses ₹{int(round(total_expenses)):,}, "
        f"booked sales revenue ₹{int(round(total_booked_rev)):,} (cash received ₹{int(round(total_cash_rec)):,}). "
        f"Net {pl_word_en} is ₹{int(round(abs(total_booked_profit))):,}{margin_en}. {cash_en}{missing_en}{proj_en}"
    )

    return ToolExecutionResult(
        tool_name="analyze_farm_profit",
        category="analytics",
        success=True,
        status="success",
        data={
            "realized_summary": {
                "total_expenses": total_expenses,
                "total_booked_revenue": total_booked_rev,
                "total_realized_cash_received": total_cash_rec,
                "total_outstanding_payments": total_outstanding,
                "total_booked_profit_loss": total_booked_profit,
                "total_realized_cash_flow": total_cash_flow,
                "overall_margin_pct": overall_margin_pct,
                "unallocated_expenses": unallocated_expenses,
                "missing_cost_crops": missing_cost_crops,
            },
            "crop_breakdown": crop_rows,
            "projection": projection,
            "charts": charts,
        },
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "profit_analysis",
            "title": f"லாப நஷ்ட & பணப்புழக்க ஆய்வு ({target_crop.title() if target_crop else 'All Crops Profit Engine'})",
            "badge": "DETERMINISTIC P&L",
            "data": {
                "target_crop": target_crop,
                "realized_summary": {
                    "total_expenses": total_expenses,
                    "total_booked_revenue": total_booked_rev,
                    "total_realized_cash_received": total_cash_rec,
                    "total_outstanding_payments": total_outstanding,
                    "total_booked_profit_loss": total_booked_profit,
                    "total_realized_cash_flow": total_cash_flow,
                    "overall_margin_pct": overall_margin_pct,
                    "unallocated_expenses": unallocated_expenses,
                    "missing_cost_crops": missing_cost_crops,
                },
                "crop_breakdown": crop_rows,
                "projection": projection,
                "charts": charts,
                "filters": {"crop": target_crop, "date_from": date_from, "date_to": date_to},
            },
        },
    )


registry.register(
    name="analyze_farm_profit",
    category="analytics",
    description="Deterministic profit engine connecting farm expenses, sales revenue, cash flow, outstanding receivables, break-even prices, margins, and market price selling projections.",
    parameters=[
        ParameterSchema(name="crop", type="string", description="Target crop filter (optional)", required=False, default=None),
        ParameterSchema(name="date_from", type="string", description="Start date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="date_to", type="string", description="End date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="projected_qty_value", type="number", description="Unsold stock quantity for selling proceeds projection", required=False, default=None),
        ParameterSchema(name="projected_qty_unit", type="string", description="Quantity unit (quintals, bags, kg, tons)", required=False, default="quintals"),
        ParameterSchema(name="projected_acreage", type="number", description="Acreage for yield-based selling projection", required=False, default=None),
        ParameterSchema(name="market_location", type="string", description="Preferred mandi for market projection", required=False, default=None),
        ParameterSchema(name="chart_focus", type="string", description="Contextual chart focus: overview, crop_comparison, cash_flow", required=False, default="overview"),
    ],
    handler=analyze_farm_profit,
    ui_card_type="profit_analysis",
    requires_confirmation=False,
)
