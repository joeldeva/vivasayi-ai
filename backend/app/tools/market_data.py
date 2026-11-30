import os
import csv
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
import httpx

from .registry import registry, ParameterSchema, ToolExecutionResult
from .. import db

logger = logging.getLogger("vivasayi.tools.market_data")

# Safe environment variable defaults (Zero-Config compliant)
DATA_GOV_RESOURCE_ID = os.getenv("DATA_GOV_RESOURCE_ID", "9ef84268-d588-465a-a308-a864a43d0070")
DATA_GOV_CATALOG_URL = "https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi"
DEFAULT_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "agmarknet_tn_snapshot.json"
AGMARKNET_DATASET_PATH = Path(os.getenv("AGMARKNET_DATASET_PATH", str(DEFAULT_SNAPSHOT_PATH)))

# Bilingual crop normalization map aligned with AGMARKNET commodity names
COMMODITY_ALIASES: Dict[str, Dict[str, Any]] = {
    "paddy": {
        "agmarknet_names": ["Paddy(Dhan)(Common)", "Paddy(Dhan)(Basmati)", "Rice"],
        "name_ta": "நெல்",
        "name_en": "Paddy / Rice",
        "preferred_unit": "quintal",
        "advisory_ta": "அரசு நேரடி கொள்முதல் நிலையங்களில் ஈரப்பதம் 17% கீழ் இருந்தால் சிறந்த விலை கிடைக்கும்.",
        "advisory_en": "Ensure moisture is below 17% at Direct Purchase Centers for optimal grade pricing.",
    },
    "tomato": {
        "agmarknet_names": ["Tomato"],
        "name_ta": "தக்காளி",
        "name_en": "Tomato",
        "preferred_unit": "kg",
        "advisory_ta": "தரம் பிரித்து பெட்டிகளில் அனுப்பினால் கோயம்பேடு மற்றும் ஒட்டன்சத்திரம் சந்தைகளில் கூடுதல் விலை கிடைக்கும்.",
        "advisory_en": "Grade tomatoes by ripeness and size before dispatch to maximize returns across mandis.",
    },
    "onion": {
        "agmarknet_names": ["Onion", "Onion Green"],
        "name_ta": "வெங்காயம்",
        "name_en": "Onion / Shallots",
        "preferred_unit": "kg",
        "advisory_ta": "சின்ன வெங்காயம் மற்றும் பெரிய வெங்காயத்தை ஈரம் உலர்த்தி தரம் பிரித்து விற்பனை செய்யவும்.",
        "advisory_en": "Cure and grade shallots and bellary onions properly before mandi auction.",
    },
    "turmeric": {
        "agmarknet_names": ["Turmeric"],
        "name_ta": "மஞ்சள்",
        "name_en": "Turmeric",
        "preferred_unit": "quintal",
        "advisory_ta": "விரலி மஞ்சளுக்கு ஈரோடு மற்றும் சேலம் சந்தைகளில் நல்ல தேவை உள்ளது.",
        "advisory_en": "Finger turmeric attracts premium bids at Erode and Salem regulated markets.",
    },
    "cotton": {
        "agmarknet_names": ["Cotton"],
        "name_ta": "பருத்தி",
        "name_en": "Cotton",
        "preferred_unit": "quintal",
        "advisory_ta": "பருத்தி ஈரம் இல்லாமல் சுத்தமாக சேகரித்து விற்றால் அதிகபட்ச விலை பெறலாம்.",
        "advisory_en": "Minimize trash and moisture content before auction to realize top modal price.",
    },
    "banana": {
        "agmarknet_names": ["Banana", "Banana - Green"],
        "name_ta": "வாழை",
        "name_en": "Banana",
        "preferred_unit": "kg",
        "advisory_ta": "பூவன் மற்றும் நேந்திரன் ரகங்களுக்கு திருச்சி மற்றும் தஞ்சாவூர் சந்தைகளில் நல்ல கிராக்கி உள்ளது.",
        "advisory_en": "Strong demand for Poovan and Nendran varieties in Delta markets.",
    },
    "groundnut": {
        "agmarknet_names": ["Groundnut", "Groundnut pods (raw)"],
        "name_ta": "நிலக்கடலை",
        "name_en": "Groundnut",
        "preferred_unit": "quintal",
        "advisory_ta": "நன்கு காய்ந்த நிலக்கடலை காய்களுக்கு ஒழுங்குமுறை விற்பனைக்கூடங்களில் அதிக விலை கிடைக்கும்.",
        "advisory_en": "Well-dried groundnut pods fetch higher bids in regulated market e-NAM auctions.",
    },
    "maize": {
        "agmarknet_names": ["Maize"],
        "name_ta": "மக்காச்சோளம்",
        "name_en": "Maize",
        "preferred_unit": "quintal",
        "advisory_ta": "தீவன ஆலை தேவையால் மக்காச்சோளத்திற்கு சீரான விலை நிலவுகிறது.",
        "advisory_en": "Consistent poultry and feed mill demand keeping maize prices steady.",
    },
    "brinjal": {
        "agmarknet_names": ["Brinjal"],
        "name_ta": "கத்திரிக்காய்",
        "name_en": "Brinjal",
        "preferred_unit": "kg",
        "advisory_ta": "பூச்சி தாக்குதல் இல்லாத பளபளப்பான காய்களுக்கு அதிக வரவேற்பு உள்ளது.",
        "advisory_en": "Borer-free glossy brinjals command top rates in wholesale auctions.",
    },
    "sugarcane": {
        "agmarknet_names": ["Sugarcane"],
        "name_ta": "கரும்பு",
        "name_en": "Sugarcane",
        "preferred_unit": "quintal",
        "advisory_ta": "அரசு பரிந்துரை விலை (FRP) மற்றும் மாநில ஊக்கத்தொகை அடிப்படையில் ஆலைகள் கொள்முதல் செய்கின்றன.",
        "advisory_en": "Purchased by sugar mills based on statutory FRP plus state incentive.",
    },
}


def get_data_gov_api_key() -> str:
    """Read DATA_GOV_API_KEY dynamically from environment so runtime changes/tests are respected."""
    return os.getenv("DATA_GOV_API_KEY", "").strip()


def normalize_price_units(
    min_price: float,
    max_price: float,
    modal_price: float,
    raw_unit: str = "Quintal",
) -> Dict[str, Any]:
    """
    Normalize commodity prices across Quintal (100 kg), Kilogram (1 kg), and Ton (1000 kg).
    Returns normalized min/max/modal dicts for both Quintal and Kilogram.
    """
    u = (raw_unit or "Quintal").strip().lower()
    if "kg" in u or "kilo" in u:
        factor_to_kg = 1.0
    elif "ton" in u or "tonne" in u:
        factor_to_kg = 1.0 / 1000.0
    else:
        # Standard AGMARKNET unit is Rs. per Quintal (100 kg)
        factor_to_kg = 1.0 / 100.0

    kg_min = round(float(min_price) * factor_to_kg, 2)
    kg_max = round(float(max_price) * factor_to_kg, 2)
    kg_modal = round(float(modal_price) * factor_to_kg, 2)

    qtl_min = round(kg_min * 100.0, 2)
    qtl_max = round(kg_max * 100.0, 2)
    qtl_modal = round(kg_modal * 100.0, 2)

    def _clean(v: float):
        return int(v) if v == int(v) else v

    return {
        "raw_unit": raw_unit or "Quintal",
        "per_quintal": {
            "min": _clean(qtl_min),
            "max": _clean(qtl_max),
            "modal": _clean(qtl_modal),
        },
        "per_kg": {
            "min": _clean(kg_min),
            "max": _clean(kg_max),
            "modal": _clean(kg_modal),
        },
    }


def _match_crop_meta(crop: Optional[str]) -> Optional[Dict[str, Any]]:
    if not crop:
        return None
    c = crop.lower().strip()
    if any(k in c for k in ["paddy", "rice", "நெல்", "அரிசி"]):
        return {"key": "paddy", **COMMODITY_ALIASES["paddy"]}
    if any(k in c for k in ["tomato", "தக்காளி"]):
        return {"key": "tomato", **COMMODITY_ALIASES["tomato"]}
    if any(k in c for k in ["onion", "shallot", "வெங்காயம்"]):
        return {"key": "onion", **COMMODITY_ALIASES["onion"]}
    if any(k in c for k in ["turmeric", "மஞ்சள்"]):
        return {"key": "turmeric", **COMMODITY_ALIASES["turmeric"]}
    if any(k in c for k in ["cotton", "பருத்தி"]):
        return {"key": "cotton", **COMMODITY_ALIASES["cotton"]}
    if any(k in c for k in ["banana", "plantain", "வாழை"]):
        return {"key": "banana", **COMMODITY_ALIASES["banana"]}
    if any(k in c for k in ["groundnut", "peanut", "நிலக்கடலை", "வேர்க்கடலை"]):
        return {"key": "groundnut", **COMMODITY_ALIASES["groundnut"]}
    if any(k in c for k in ["maize", "corn", "மக்காச்சோளம்"]):
        return {"key": "maize", **COMMODITY_ALIASES["maize"]}
    if any(k in c for k in ["brinjal", "eggplant", "கத்திரிக்காய்"]):
        return {"key": "brinjal", **COMMODITY_ALIASES["brinjal"]}
    if any(k in c for k in ["sugarcane", "கரும்பு"]):
        return {"key": "sugarcane", **COMMODITY_ALIASES["sugarcane"]}
    # Pass-through unknown commodity query directly to AGMARKNET search
    return {
        "key": c,
        "agmarknet_names": [crop.strip().title()],
        "name_ta": crop.strip(),
        "name_en": crop.strip().title(),
        "preferred_unit": "quintal",
        "advisory_ta": "சந்தை வரத்து மற்றும் தரத்திற்கேற்ப விலை மாறுபடும்.",
        "advisory_en": "Prices vary based on mandi arrivals and produce grade.",
    }


def _normalize_record(raw: Dict[str, Any], crop_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Normalize either an API record or downloaded CSV/JSON record into unified market structure."""
    min_p = float(raw.get("min_price") or raw.get("Min_Price") or 0)
    max_p = float(raw.get("max_price") or raw.get("Max_Price") or 0)
    modal_p = float(raw.get("modal_price") or raw.get("Modal_Price") or 0)
    raw_unit = raw.get("unit") or "Quintal"
    norm = normalize_price_units(min_p, max_p, modal_p, raw_unit=raw_unit)

    commodity = raw.get("commodity") or raw.get("Commodity") or (crop_meta["name_en"] if crop_meta else "Commodity")
    market = raw.get("market") or raw.get("Market") or "Regulated Market"
    district = raw.get("district") or raw.get("District") or ""
    state = raw.get("state") or raw.get("State") or "Tamil Nadu"
    variety = raw.get("variety") or raw.get("Variety") or "FAQ / Local"
    grade = raw.get("grade") or raw.get("Grade") or "FAQ"
    arrival_date = raw.get("arrival_date") or raw.get("Arrival_Date") or ""

    return {
        "state": state,
        "district": district,
        "market": market,
        "market_ta": raw.get("market_ta") or market,
        "commodity": commodity,
        "crop_key": raw.get("crop_key") or (crop_meta["key"] if crop_meta else commodity.lower()),
        "crop_ta": raw.get("crop_ta") or (crop_meta["name_ta"] if crop_meta else commodity),
        "variety": variety,
        "grade": grade,
        "arrival_date": arrival_date,
        "raw_unit": raw_unit,
        "min_price": norm["per_quintal"]["min"],
        "max_price": norm["per_quintal"]["max"],
        "modal_price": norm["per_quintal"]["modal"],
        "per_quintal": norm["per_quintal"],
        "per_kg": norm["per_kg"],
        "trend": raw.get("trend", "stable"),
    }


def load_attributed_snapshot(dataset_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Load an attributed downloaded AGMARKNET dataset (JSON or CSV) with visible dates.
    Never invents fictional live prices.
    """
    path = dataset_path or AGMARKNET_DATASET_PATH
    if not path.exists():
        logger.warning(f"Attributed AGMARKNET dataset file not found at {path}")
        return {"metadata": {"dataset_date": "Unavailable", "source_url": DATA_GOV_CATALOG_URL}, "records": []}

    try:
        if path.suffix.lower() == ".csv":
            records = []
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    records.append(row)
            first_date = records[0].get("Arrival_Date") or records[0].get("arrival_date") if records else "Downloaded CSV"
            return {
                "metadata": {
                    "dataset_title": f"Downloaded AGMARKNET CSV ({path.name})",
                    "source_name": "AGMARKNET / data.gov.in Downloaded CSV",
                    "source_url": DATA_GOV_CATALOG_URL,
                    "dataset_date": first_date,
                },
                "records": records,
            }
        else:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Failed to read attributed dataset at {path}: {e}")
        return {"metadata": {"dataset_date": "Error", "source_url": DATA_GOV_CATALOG_URL}, "records": []}


async def _fetch_live_data_gov(
    api_key: str,
    commodity_names: Optional[List[str]] = None,
    district: Optional[str] = None,
    market: Optional[str] = None,
    state: str = "Tamil Nadu",
) -> Optional[List[Dict[str, Any]]]:
    """
    Fetch real current daily mandi prices from data.gov.in AGMARKNET API.
    Returns None if API call fails or is unreachable.
    """
    url = f"https://api.data.gov.in/resource/{DATA_GOV_RESOURCE_ID}"
    base_params: Dict[str, Any] = {
        "api-key": api_key,
        "format": "json",
        "limit": 50,
    }
    if state:
        base_params["filters[state]"] = state
    if district:
        base_params["filters[district]"] = district.strip().title()
    if market:
        base_params["filters[market]"] = market.strip().title()

    queries_to_try = []
    if commodity_names:
        for cname in commodity_names:
            p = dict(base_params)
            p["filters[commodity]"] = cname
            queries_to_try.append(p)
    else:
        queries_to_try.append(base_params)

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            for params in queries_to_try:
                resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    payload = resp.json()
                    records = payload.get("records", [])
                    if records:
                        return records
                elif resp.status_code in (401, 403):
                    logger.warning(f"data.gov.in API authentication rejected (HTTP {resp.status_code})")
                    return None
        return []
    except Exception as e:
        logger.warning(f"data.gov.in API request failed ({repr(e)})")
        return None


def _filter_snapshot_records(
    raw_records: List[Dict[str, Any]],
    crop_meta: Optional[Dict[str, Any]],
    district: Optional[str],
    market: Optional[str],
) -> List[Dict[str, Any]]:
    """Filter attributed snapshot records by crop, district, or market."""
    candidates = [_normalize_record(r, crop_meta=crop_meta) for r in raw_records]

    # 1. Filter by crop if requested
    if crop_meta:
        ckey = crop_meta["key"]
        ag_names = [a.lower() for a in crop_meta.get("agmarknet_names", [])]
        crop_filtered = [
            rec for rec in candidates
            if rec["crop_key"] == ckey
            or rec["commodity"].lower() in ag_names
            or ckey in rec["commodity"].lower()
        ]
        if crop_filtered:
            candidates = crop_filtered
        else:
            return []

    # 2. Rank/prioritize by district & market matches
    if district or market:
        d_lower = (district or "").lower().strip()
        m_lower = (market or "").lower().strip()

        def match_score(rec: Dict[str, Any]) -> int:
            score = 0
            rec_m = rec["market"].lower()
            rec_m_ta = rec["market_ta"]
            rec_d = rec["district"].lower()
            if m_lower and (m_lower in rec_m or rec_m in m_lower or m_lower in rec_m_ta):
                score += 10
            if d_lower and (d_lower in rec_d or rec_d in d_lower):
                score += 5
            return score

        exact = [r for r in candidates if match_score(r) > 0]
        others = [r for r in candidates if match_score(r) == 0]
        if exact:
            exact.sort(key=lambda r: (match_score(r), r["modal_price"]), reverse=True)
            # Keep matching market(s) first, followed by comparison peers for the same crop
            return exact + others[:4]

    # Sort highest modal price first for fair comparison
    candidates.sort(key=lambda r: r["modal_price"], reverse=True)
    return candidates


async def get_market_prices(
    crop: Optional[str] = None,
    district: Optional[str] = None,
    market: Optional[str] = None,
    state: str = "Tamil Nadu",
) -> Any:
    """
    Retrieve commodity market intelligence via AGMARKNET / data.gov.in API,
    normalizing Quintal & Kg prices and rendering comparison tables.
    If API key is unavailable, displays/announces 'Key not set' gracefully and serves
    attributed downloaded datasets with visible dates. Never fabricates live prices.
    """
    if not crop and not district and not market:
        return ToolExecutionResult(
            tool_name="get_market_prices",
            category="market",
            success=False,
            status="needs_clarification",
            error="Missing crop, district, or market",
            spoken_text_ta="எந்த பயிர், மாவட்டம் அல்லது சந்தையின் விலையை அறிய வேண்டும்? (நெல், தக்காளி, வெங்காயம், மஞ்சள், பருத்தி, வாழை)",
            spoken_text_en="Which crop, district, or mandi market price would you like to check?",
            ui_card={
                "type": "clarification",
                "title": "விளக்கம் தேவை (Crop or Market Needed)",
                "badge": "MARKET",
                "data": {
                    "missing_parameter": "crop",
                    "prompt": "எந்த பயிர் அல்லது சந்தையின் விலையை அறிய வேண்டும்?",
                },
            },
        )

    crop_meta = _match_crop_meta(crop)
    api_key = get_data_gov_api_key()
    cache_key = f"{crop_meta['key'] if crop_meta else 'all'}_{(district or '').lower()}_{(market or '').lower()}".strip("_")

    records: List[Dict[str, Any]] = []
    is_live = False
    is_cached = False
    is_stale = False
    api_key_status = "Key not set" if not api_key else "configured"
    data_mode = "attributed_snapshot"
    dataset_date = ""
    source_name = "AGMARKNET / data.gov.in"
    source_url = DATA_GOV_CATALOG_URL

    # 1. Attempt Live data.gov.in API if API Key is configured
    if api_key:
        live_raw = await _fetch_live_data_gov(
            api_key=api_key,
            commodity_names=crop_meta.get("agmarknet_names") if crop_meta else None,
            district=district,
            market=market,
            state=state,
        )
        if live_raw:
            records = [_normalize_record(r, crop_meta=crop_meta) for r in live_raw]
            is_live = True
            data_mode = "live_api"
            dataset_date = records[0].get("arrival_date") or "Live Today"
            db.save_market_cache(
                query_key=cache_key,
                commodity=crop_meta["name_en"] if crop_meta else (crop or "All"),
                district=district,
                market=market,
                source_name="data.gov.in AGMARKNET Live API",
                records=records,
            )
        else:
            # API key set, but live endpoint unavailable/empty -> check SQLite cache before snapshot
            cached = db.get_market_cache(cache_key)
            if cached and cached.get("records"):
                records = cached["records"]
                is_cached = True
                is_stale = cached["is_stale"]
                data_mode = "cached_api"
                dataset_date = records[0].get("arrival_date") or cached["cached_at"][:10]
                api_key_status = "API Unavailable (Cached)"
            else:
                api_key_status = "API Unavailable"

    # 2. If API key not set or API unreachable without cache -> load attributed downloaded dataset
    if not records:
        snapshot = load_attributed_snapshot()
        meta = snapshot.get("metadata", {})
        dataset_date = meta.get("dataset_date", "Unknown Date")
        source_name = meta.get("source_name", "AGMARKNET / data.gov.in Snapshot")
        source_url = meta.get("source_url", DATA_GOV_CATALOG_URL)
        raw_rows = snapshot.get("records", [])
        records = _filter_snapshot_records(raw_rows, crop_meta=crop_meta, district=district, market=market)
        is_live = False
        data_mode = "attributed_snapshot"

    # 3. Handle no matching records cleanly (never fabricate!)
    if not records:
        crop_label = crop_meta["name_en"] if crop_meta else (crop or "Commodity")
        loc_label = market or district or state
        msg_ta = f"{loc_label} பகுதியில் {crop_label} விலை விவரம் கிடைக்கவில்லை. (API status: {api_key_status})"
        msg_en = f"No AGMARKNET records found for {crop_label} in {loc_label}. (API status: {api_key_status})"
        return {
            "card_title": f"சந்தை விலை ({crop_label})",
            "card_badge": f"{api_key_status.upper()} • NO MATCH",
            "card_data": {
                "crop": crop_label,
                "crop_ta": crop_meta["name_ta"] if crop_meta else crop_label,
                "mandi": loc_label,
                "mandi_ta": loc_label,
                "modal_price": 0,
                "min_price": 0,
                "max_price": 0,
                "unit": "Quintal",
                "unit_ta": "குவிண்டால்",
                "api_key_status": api_key_status,
                "is_live": is_live,
                "data_mode": data_mode,
                "dataset_date": dataset_date,
                "source_name": source_name,
                "source_url": source_url,
                "comparison_rows": [],
                "advisory_ta": msg_ta,
                "advisory_en": msg_en,
            },
            "spoken_text_ta": msg_ta,
            "spoken_text_en": msg_en,
        }

    # 4. Build primary summary & comparison rows
    primary = records[0]
    comparison_rows = records[:8]
    best_market_row = max(comparison_rows, key=lambda r: r["modal_price"])

    pref_unit = crop_meta["preferred_unit"] if crop_meta else "quintal"
    advisory_ta = crop_meta["advisory_ta"] if crop_meta else "மண்டி வரத்து மற்றும் தரத்திற்கேற்ப விலை மாறுபடும்."
    advisory_en = crop_meta["advisory_en"] if crop_meta else "Mandi rates depend on quality grade and daily arrivals."

    # Truthful Source & Key Status Badge
    if is_live:
        card_badge = f"AGMARKNET LIVE ({dataset_date})"
        status_prefix_ta = f"AGMARKNET நேரலை தரவு ({primary['arrival_date']}): "
        status_prefix_en = f"Live AGMARKNET data ({primary['arrival_date']}): "
    elif is_cached:
        tag = "STALE CACHE" if is_stale else "CACHED API"
        card_badge = f"{tag} ({dataset_date})"
        status_prefix_ta = f"சேமிக்கப்பட்ட AGMARKNET தரவு ({dataset_date}): "
        status_prefix_en = f"Cached AGMARKNET data ({dataset_date}): "
    else:
        badge_prefix = "KEY NOT SET" if not api_key else "API UNAVAILABLE"
        card_badge = f"{badge_prefix} • SNAPSHOT ({dataset_date})"
        if not api_key:
            status_prefix_ta = f"நேரலை API விசை அமைக்கப்படவில்லை (Key not set). {dataset_date} தேதியிட்ட AGMARKNET பதிவிறக்க தரவின்படி, "
            status_prefix_en = f"Live data.gov.in API key not set. Based on attributed AGMARKNET snapshot dated {dataset_date}, "
        else:
            status_prefix_ta = f"நேரலை API இணைப்பு கிடைக்கவில்லை. {dataset_date} தேதியிட்ட AGMARKNET பதிவிறக்க தரவின்படி, "
            status_prefix_en = f"Live API unavailable. Based on attributed AGMARKNET snapshot dated {dataset_date}, "

    # Normalized spoken prices (Quintal + Kg)
    qtl_modal = primary["per_quintal"]["modal"]
    kg_modal = primary["per_kg"]["modal"]
    qtl_min = primary["per_quintal"]["min"]
    qtl_max = primary["per_quintal"]["max"]
    kg_min = primary["per_kg"]["min"]
    kg_max = primary["per_kg"]["max"]

    if pref_unit == "kg":
        price_phrase_ta = f"கிலோவுக்கு ₹{kg_modal} (குவிண்டாலுக்கு ₹{qtl_modal:,}; வரம்பு ₹{kg_min} முதல் ₹{kg_max} வரை)"
        price_phrase_en = f"₹{kg_modal} per kg (₹{qtl_modal:,} per quintal; range ₹{kg_min}–₹{kg_max}/kg)"
    else:
        price_phrase_ta = f"குவிண்டாலுக்கு ₹{qtl_modal:,} (கிலோவுக்கு ₹{kg_modal}; வரம்பு ₹{qtl_min:,} முதல் ₹{qtl_max:,} வரை)"
        price_phrase_en = f"₹{qtl_modal:,} per quintal (₹{kg_modal} per kg; range ₹{qtl_min:,}–₹{qtl_max:,}/qtl)"

    comp_phrase_ta = ""
    comp_phrase_en = ""
    if len(comparison_rows) > 1 and best_market_row["market"] != primary["market"]:
        comp_phrase_ta = f" ஒப்பீட்டளவில் {best_market_row['market_ta']} சந்தையில் அதிகபட்சமாக குவிண்டாலுக்கு ₹{best_market_row['per_quintal']['modal']:,} (கிலோ ₹{best_market_row['per_kg']['modal']}) கிடைக்கிறது."
        comp_phrase_en = f" Across compared markets, {best_market_row['market']} offers the highest modal rate at ₹{best_market_row['per_quintal']['modal']:,}/qtl (₹{best_market_row['per_kg']['modal']}/kg)."

    spoken_ta = (
        f"{status_prefix_ta}"
        f"{primary['market_ta']} ({primary['district']}) சந்தையில் {primary['crop_ta']} ({primary['variety']}) விலை "
        f"{price_phrase_ta}.{comp_phrase_ta} {advisory_ta}"
    )
    spoken_en = (
        f"{status_prefix_en}"
        f"at {primary['market']} ({primary['district']}), {primary['commodity']} ({primary['variety']}) modal price is "
        f"{price_phrase_en}.{comp_phrase_en} {advisory_en}"
    )

    return {
        "card_title": f"சந்தை விலை ஒப்பீடு ({primary['commodity']} — AGMARKNET)",
        "card_badge": card_badge,
        "card_data": {
            "crop": primary["commodity"],
            "crop_ta": primary["crop_ta"],
            "mandi": primary["market"],
            "mandi_ta": primary["market_ta"],
            "district": primary["district"],
            "state": primary["state"],
            "variety": primary["variety"],
            "grade": primary["grade"],
            "arrival_date": primary["arrival_date"],
            "dataset_date": dataset_date,
            "modal_price": primary["modal_price"],
            "min_price": primary["min_price"],
            "max_price": primary["max_price"],
            "unit": "Quintal",
            "unit_ta": "குவிண்டால்",
            "preferred_unit": pref_unit,
            "per_quintal": primary["per_quintal"],
            "per_kg": primary["per_kg"],
            "trend": primary["trend"],
            "is_live": is_live,
            "is_cached": is_cached,
            "is_stale": is_stale,
            "api_key_status": api_key_status,
            "data_mode": data_mode,
            "source_name": source_name,
            "source_url": source_url,
            "best_market": best_market_row["market"],
            "comparison_rows": comparison_rows,
            "advisory_ta": advisory_ta,
            "advisory_en": advisory_en,
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


# Register upgraded AGMARKNET market intelligence tool
registry.register(
    name="get_market_prices",
    category="market",
    description="Get AGMARKNET / data.gov.in commodity market prices with variety, arrival date, normalized quintal and kilogram rates, and cross-market comparison tables for Tamil Nadu crops, districts, and mandis.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop/commodity name (paddy, tomato, onion, turmeric, cotton, banana, groundnut, maize, brinjal)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="district",
            type="string",
            description="District name (e.g. Thanjavur, Dindigul, Madurai, Erode, Salem, Chennai, Tiruppur)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="market",
            type="string",
            description="Specific mandi or market name (e.g. Oddanchatram, Koyambedu, Erode, Paravai, Rajapalayam)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="state",
            type="string",
            description="State filter for AGMARKNET query",
            required=False,
            default="Tamil Nadu",
        ),
    ],
    handler=get_market_prices,
    ui_card_type="market_price",
    requires_confirmation=False,
)
