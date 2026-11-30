import re
import logging
from datetime import datetime, date
from typing import Dict, Any, Optional, List

from .. import db
from .registry import registry, ParameterSchema, ToolExecutionResult
from .expense_parser import parse_transaction_date, extract_crop_from_text
from .weather_geo import TAMIL_NADU_GAZETTEER

logger = logging.getLogger("vivasayi.tools.farm_memory")

TAMIL_ACRE_WORDS = {
    "ஒரு": 1.0, "ஒன்று": 1.0, "இரண்டு": 2.0, "ரெண்டு": 2.0, "மூன்று": 3.0, "மூணு": 3.0,
    "நான்கு": 4.0, "நாலு": 4.0, "ஐந்து": 5.0, "அஞ்சு": 5.0, "ஆறு": 6.0, "ஏழு": 7.0,
    "எட்டு": 8.0, "ஒன்பது": 9.0, "பத்து": 10.0, "அரை": 0.5, "கால்": 0.25,
}

MONTH_MAP = {
    "january": 1, "jan": 1, "ஜனவரி": 1,
    "february": 2, "feb": 2, "பிப்ரவரி": 2,
    "march": 3, "mar": 3, "மார்ச்": 3,
    "april": 4, "apr": 4, "ஏப்ரல்": 4,
    "may": 5, "மே": 5,
    "june": 6, "jun": 6, "ஜூன்": 6,
    "july": 7, "jul": 7, "ஜூலை": 7,
    "august": 8, "aug": 8, "ஆகஸ்ட்": 8,
    "september": 9, "sep": 9, "செப்டம்பர்": 9,
    "october": 10, "oct": 10, "அக்டோபர்": 10,
    "november": 11, "nov": 11, "நவம்பர்": 11,
    "december": 12, "dec": 12, "டிசம்பர்": 12,
}


def parse_sowing_date(text: str, reference_date: Optional[date] = None) -> Optional[str]:
    """Extract explicit or relative sowing date, returning None if no date expression is spoken."""
    ref = reference_date or datetime.now().date()
    t = text.lower()

    # Check relative date words or numeric dates first
    if any(k in t for k in ["நேற்று", "நேத்து", "இன்று", "இன்னைக்கு", "முந்தாநேற்று", "yesterday", "today", "days ago", "நாட்களுக்கு முன்"]) or re.search(r'\d{1,4}[/-]\d{1,2}[/-]\d{2,4}', text):
        return parse_transaction_date(text, reference_date=ref)

    # Check named months: "June 15", "15 June", "ஜூன் 15"
    for m_name, m_num in MONTH_MAP.items():
        pat1 = re.search(rf'{re.escape(m_name)}\s+(\d{{1,2}})(?:\s*,?\s*(\d{{4}}))?', t)
        if pat1:
            try:
                dy = int(pat1.group(1))
                yr = int(pat1.group(2)) if pat1.group(2) else ref.year
                return date(yr, m_num, dy).strftime("%Y-%m-%d")
            except ValueError:
                pass
        pat2 = re.search(rf'(\d{{1,2}})\s+{re.escape(m_name)}(?:\s*,?\s*(\d{{4}}))?', t)
        if pat2:
            try:
                dy = int(pat2.group(1))
                yr = int(pat2.group(2)) if pat2.group(2) else ref.year
                return date(yr, m_num, dy).strftime("%Y-%m-%d")
            except ValueError:
                pass

    return None


def _extract_acreage_value(text: str) -> Optional[float]:
    m = re.search(r'(\d+(?:\.\d+)?)\s*(?:acre|acres|ஏக்கர்|ஏக்)', text, re.I)
    if m:
        return float(m.group(1))
    for w, val in TAMIL_ACRE_WORDS.items():
        if f"{w} ஏக்கர்" in text:
            return val
    return None


def _extract_budget_value(text: str) -> Optional[float]:
    m = re.search(r'(?:பட்ஜெட்|budget|செலவு வரம்பு)\s*(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)', text, re.I)
    if m:
        return float(m.group(1).replace(",", ""))
    m2 = re.search(r'(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:ரூபாய்)?\s*(?:பட்ஜெட்|budget)', text, re.I)
    if m2:
        return float(m2.group(1).replace(",", ""))
    return None


def _extract_plot_name(text: str) -> Optional[str]:
    # English plot patterns: "East Field", "South Plot", "Plot 2", "Field A"
    m_en = re.search(r'\b([A-Za-z0-9]+\s+(?:Field|Plot|Farm|Garden)|(?:Plot|Field)\s+[A-Za-z0-9]+)\b', text, re.I)
    if m_en:
        cand = m_en.group(1).strip()
        if cand.lower() not in (
            "my field", "my plot", "my farm", "the field", "the plot", "the farm",
            "a plot", "a field", "a farm", "each plot", "your farm", "this farm",
        ):
            return cand.title()

    # Tamil plot patterns: "கிழக்கு வயல்", "தெற்கு தோட்டம்", "வயல் 1"
    m_ta = re.search(r'([^\s,0-9]{2,20}\s+(?:வயல்|தோட்டம்|நிலம்|காடு)|(?:வயல்|பிளாட்)\s+\d+)', text)
    if m_ta:
        cand = m_ta.group(1).strip()
        if not any(cand.startswith(p) for p in ("என் ", "இந்த ", "அந்த ")):
            return cand

    return None


def parse_farm_memory_utterance(text: str) -> Dict[str, Any]:
    """Extract farmer profile, preference, location, and plot fields from natural voice utterances."""
    t = text.lower().strip()
    result: Dict[str, Any] = {"preferences": {}}

    # 1. Farmer Name
    m_name_ta = re.search(r'(?:என் பெயர்|பெயர்)\s+([^\s,0-9]+)', text)
    m_name_en = re.search(r'(?:my name is|i am|call me)\s+([A-Za-z][A-Za-z\s]{1,25}?)(?=\s*(?:from|in|and|,|$))', text, re.I)
    if m_name_ta:
        result["farmer_name"] = m_name_ta.group(1).strip()
    elif m_name_en:
        result["farmer_name"] = m_name_en.group(1).strip().title()

    # 2. Location & District via Tamil Nadu Gazetteer
    sorted_places = sorted(TAMIL_NADU_GAZETTEER.keys(), key=lambda x: len(x), reverse=True)
    for place in sorted_places:
        if place in t:
            info = TAMIL_NADU_GAZETTEER[place]
            result["location_name"] = info["name_en"]
            result["district"] = info["district"]
            break

    # 3. Language Preference
    if any(k in t for k in ["மொழி தமிழ்", "tamil language", "language to tamil", "prefer tamil", "speak tamil"]):
        result["preferred_language"] = "ta"
    elif any(k in t for k in ["மொழி ஆங்கிலம்", "english language", "language to english", "prefer english", "speak english"]):
        result["preferred_language"] = "en"

    # 4. Preferences (Farming style, irrigation, soil)
    if any(k in t for k in ["இயற்கை விவசாயம்", "இயற்கை", "organic"]):
        result["preferences"]["farming_style"] = "organic"
    if any(k in t for k in ["சொட்டு நீர்", "drip"]):
        result["preferences"]["irrigation_type"] = "drip"
    elif any(k in t for k in ["தெளிப்பு நீர்", "sprinkler"]):
        result["preferences"]["irrigation_type"] = "sprinkler"
    elif any(k in t for k in ["வாய்க்கால்", "canal"]):
        result["preferences"]["irrigation_type"] = "canal"
    elif any(k in t for k in ["போர்வெல்", "ஆழ்துளை", "borewell"]):
        result["preferences"]["irrigation_type"] = "borewell"

    if any(k in t for k in ["கரிசல்", "black soil"]):
        result["preferences"]["soil_type"] = "black"
    elif any(k in t for k in ["செம்மண்", "red soil"]):
        result["preferences"]["soil_type"] = "red"
    elif any(k in t for k in ["களிமண்", "clay"]):
        result["preferences"]["soil_type"] = "clay"
    elif any(k in t for k in ["மணல்", "sandy"]):
        result["preferences"]["soil_type"] = "sandy"

    # 5. Plot / Crop / Acreage / Sowing Date / Budget
    plot_name = _extract_plot_name(text)
    crop = extract_crop_from_text(text)
    acreage = _extract_acreage_value(text)
    sowing_date = parse_sowing_date(text)
    budget = _extract_budget_value(text)

    if plot_name or crop or acreage is not None or sowing_date is not None:
        result["plot_name"] = plot_name
        result["crop"] = crop
        result["acreage"] = acreage
        result["sowing_date"] = sowing_date
        result["plot_budget"] = budget if (plot_name or crop) else None
        if result["preferences"].get("irrigation_type"):
            result["plot_irrigation"] = result["preferences"]["irrigation_type"]
        if result["preferences"].get("soil_type"):
            result["plot_soil"] = result["preferences"]["soil_type"]

    # Profile-level seasonal budget when no specific plot/crop is targeted
    if budget is not None and not (plot_name or crop):
        result["seasonal_budget"] = budget
    elif budget is not None and any(k in t for k in ["பண்ணை பட்ஜெட்", "seasonal budget", "total budget", "மொத்த பட்ஜெட்"]):
        result["seasonal_budget"] = budget

    return result


def update_farm_memory(
    farmer_name: Optional[str] = None,
    preferred_language: Optional[str] = None,
    location_name: Optional[str] = None,
    district: Optional[str] = None,
    seasonal_budget: Optional[float] = None,
    preferences: Optional[Dict[str, Any]] = None,
    plot_name: Optional[str] = None,
    crop: Optional[str] = None,
    acreage: Optional[float] = None,
    sowing_date: Optional[str] = None,
    soil_type: Optional[str] = None,
    irrigation_type: Optional[str] = None,
    plot_budget: Optional[float] = None,
) -> Any:
    """Persistently save or update farmer profile, preferences, location, and/or farm plots."""
    has_profile_update = any([
        farmer_name is not None,
        preferred_language is not None,
        location_name is not None,
        district is not None,
        seasonal_budget is not None,
        bool(preferences),
    ])
    has_plot_update = any([
        plot_name is not None,
        crop is not None,
        acreage is not None,
        sowing_date is not None,
        plot_budget is not None,
    ])

    if not has_profile_update and not has_plot_update:
        return ToolExecutionResult(
            tool_name="update_farm_memory",
            category="memory",
            success=False,
            status="needs_clarification",
            spoken_text_ta="எந்த பண்ணை தகவலை சேமிக்க வேண்டும் என்று சொல்லுங்கள்? (பெயர், ஊர், வயல், பயிர், ஏக்கர் அல்லது பட்ஜெட்)",
            spoken_text_en="What farm detail would you like me to save? (name, location, plot, crop, acreage, or budget)",
            ui_card={"type": "clarification", "title": "பண்ணை தகவல் தேவை", "badge": "FARM MEMORY", "data": {"prompt": "பெயர், ஊர், பயிர் அல்லது ஏக்கர் விவரம் சொல்லுங்கள்."}},
        )

    if has_profile_update:
        db.upsert_farmer_profile(
            farmer_name=farmer_name,
            preferred_language=preferred_language,
            location_name=location_name,
            district=district,
            seasonal_budget=seasonal_budget,
            preferences_update=preferences,
        )

    plot_res = None
    if has_plot_update:
        plot_res = db.upsert_farm_plot(
            plot_name=plot_name,
            crop=crop,
            acreage=acreage,
            sowing_date=sowing_date,
            soil_type=soil_type,
            irrigation_type=irrigation_type,
            budget=plot_budget,
        )

    memory = db.get_full_farm_memory()
    parts_ta = []
    parts_en = []
    if farmer_name:
        parts_ta.append(f"பெயர்: {farmer_name}")
        parts_en.append(f"name: {farmer_name}")
    if location_name or district:
        loc_disp = f"{location_name or ''} ({district or ''})".strip()
        parts_ta.append(f"இடம்: {loc_disp}")
        parts_en.append(f"location: {loc_disp}")
    if seasonal_budget is not None:
        parts_ta.append(f"பட்ஜெட்: ₹{int(round(seasonal_budget)):,}")
        parts_en.append(f"budget: ₹{int(round(seasonal_budget)):,}")
    if plot_res:
        p = plot_res["plot"]
        crop_s = p["crop"] or ""
        acre_s = f"{p['acreage']} ஏக்கர்" if p.get("acreage") is not None else ""
        parts_ta.append(f"வயல் '{p['plot_name']}' ({crop_s} {acre_s})".strip())
        parts_en.append(f"plot '{p['plot_name']}' ({crop_s} {p.get('acreage') or ''} acres)".strip())

    detail_ta = ", ".join(parts_ta) if parts_ta else "விவரங்கள்"
    detail_en = ", ".join(parts_en) if parts_en else "details"
    spoken_ta = f"உங்கள் பண்ணை நினைவகத்தில் சேமிக்கப்பட்டது: {detail_ta}."
    spoken_en = f"Saved to your persistent farm memory: {detail_en}."

    return ToolExecutionResult(
        tool_name="update_farm_memory",
        category="memory",
        success=True,
        status="success",
        data=memory,
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "farm_memory",
            "title": "பண்ணை சுயவிவரம் & வயல்கள் (Farm Memory Saved)",
            "badge": "MEMORY SAVED",
            "data": {**memory, "action_note_ta": spoken_ta, "action_note_en": spoken_en},
        },
    )


def get_farm_memory(crop: Optional[str] = None) -> Any:
    """
    Retrieve saved farmer profile, preferences, plots, and farming history.
    NEVER invents missing profile information — unset fields remain None / Not Set.
    """
    memory = db.get_full_farm_memory()
    prof = memory["profile"]
    plots = memory["plots"]
    if crop:
        plots = [p for p in plots if (p.get("crop") or "").lower() == crop.lower()]
        memory = {**memory, "plots": plots}

    if not prof["is_configured"] and not plots and not memory["recent_history"]:
        spoken_ta = "உங்கள் பண்ணை சுயவிவரம் மற்றும் வயல் விவரங்கள் இன்னும் பதிவு செய்யப்படவில்லை. உங்கள் ஊர், பயிர் மற்றும் ஏக்கர் அளவை சொல்லுங்கள், நான் நினைவில் வைத்துக் கொள்கிறேன்."
        spoken_en = "No farm profile or plot records have been saved yet. Tell me your location, crops, and acreage and I will remember them."
        badge = "NO PROFILE SET"
    else:
        chunks_ta = []
        chunks_en = []
        if prof["farmer_name"]:
            chunks_ta.append(f"பெயர் {prof['farmer_name']}")
            chunks_en.append(f"farmer {prof['farmer_name']}")
        if prof["location_name"] or prof["district"]:
            chunks_ta.append(f"இடம் {prof['location_name'] or prof['district']}")
            chunks_en.append(f"location {prof['location_name'] or prof['district']}")
        if prof["seasonal_budget"] is not None:
            chunks_ta.append(f"பட்ஜெட் ₹{int(round(prof['seasonal_budget'])):,}")
            chunks_en.append(f"budget ₹{int(round(prof['seasonal_budget'])):,}")
        if plots:
            p_desc_ta = ", ".join([f"{p['plot_name']} ({p.get('crop') or 'பயிர் இல்லை'}, {p.get('acreage') or '?'} ஏக்கர்)" for p in plots[:3]])
            p_desc_en = ", ".join([f"{p['plot_name']} ({p.get('crop') or 'unset crop'}, {p.get('acreage') or '?'} ac)" for p in plots[:3]])
            chunks_ta.append(f"வயல்கள்: {p_desc_ta}")
            chunks_en.append(f"plots: {p_desc_en}")

        if not chunks_ta:
            chunks_ta.append(f"{len(memory['recent_history'])} சமீபத்திய பணிகள் உள்ளன")
            chunks_en.append(f"{len(memory['recent_history'])} recent history entries")

        spoken_ta = "உங்கள் பண்ணை நினைவகம்: " + "; ".join(chunks_ta) + "."
        spoken_en = "Your saved farm memory: " + "; ".join(chunks_en) + "."
        badge = f"MEMORY ({len(plots)} PLOTS)"

    return ToolExecutionResult(
        tool_name="get_farm_memory",
        category="memory",
        success=True,
        status="success",
        data=memory,
        spoken_text_ta=spoken_ta,
        spoken_text_en=spoken_en,
        ui_card={
            "type": "farm_memory",
            "title": "பண்ணை சுயவிவரம் & நினைவகம் (Farm Memory)",
            "badge": badge,
            "data": memory,
        },
    )


def delete_farm_memory(
    target_type: str = "plot",
    plot_name: Optional[str] = None,
    crop: Optional[str] = None,
    clear_field: Optional[str] = None,
) -> Any:
    """Delete a saved plot, clear a specific profile field, or reset farm profile memory."""
    if target_type == "all_profile":
        db.clear_farmer_profile(include_plots=False)
        note_ta = "உங்கள் பண்ணை சுயவிவரத் தகவல்கள் அனைத்தும் நீக்கப்பட்டன."
        note_en = "Your saved farmer profile details have been cleared."
    elif target_type == "field" and clear_field:
        field_map = {
            "budget": ["seasonal_budget"],
            "location": ["location_name", "district"],
            "name": ["farmer_name"],
            "language": ["preferred_language"],
            "preferences": ["preferences"],
        }
        cols = field_map.get(clear_field, [clear_field])
        db.upsert_farmer_profile(clear_fields=cols)
        note_ta = f"சேமிக்கப்பட்ட {clear_field} தகவல் நீக்கப்பட்டது."
        note_en = f"Cleared saved {clear_field} from farm profile."
    else:
        deleted = db.delete_farm_plot(plot_name=plot_name, crop=crop)
        if not deleted:
            return ToolExecutionResult(
                tool_name="delete_farm_memory",
                category="memory",
                success=False,
                status="error",
                spoken_text_ta="நீக்குவதற்கு பொருத்தமான வயல் பதிவு எதுவும் கிடைக்கவில்லை.",
                spoken_text_en="Could not find a matching farm plot to delete.",
            )
        note_ta = f"வயல் '{deleted['plot_name']}' நினைவகத்தில் இருந்து நீக்கப்பட்டது."
        note_en = f"Deleted farm plot '{deleted['plot_name']}' from persistent memory."

    memory = db.get_full_farm_memory()
    return ToolExecutionResult(
        tool_name="delete_farm_memory",
        category="memory",
        success=True,
        status="success",
        data=memory,
        spoken_text_ta=note_ta,
        spoken_text_en=note_en,
        ui_card={
            "type": "farm_memory",
            "title": "பண்ணை நினைவகம் புதுப்பிக்கப்பட்டது (Memory Updated)",
            "badge": "MEMORY DELETED",
            "data": {**memory, "action_note_ta": note_ta, "action_note_en": note_en},
        },
    )


registry.register(
    name="update_farm_memory",
    category="memory",
    description="Persistently store or update farmer profile, location, language, preferences, seasonal budget, and plots (crop, acreage, sowing date).",
    parameters=[
        ParameterSchema(name="farmer_name", type="string", description="Farmer name", required=False, default=None),
        ParameterSchema(name="preferred_language", type="string", description="Language preference ('ta' or 'en')", required=False, default=None),
        ParameterSchema(name="location_name", type="string", description="Village or town name", required=False, default=None),
        ParameterSchema(name="district", type="string", description="District name", required=False, default=None),
        ParameterSchema(name="seasonal_budget", type="number", description="Seasonal farm budget", required=False, default=None),
        ParameterSchema(name="preferences", type="object", description="Preferences dict (farming_style, irrigation_type, soil_type)", required=False, default=None),
        ParameterSchema(name="plot_name", type="string", description="Plot or field name", required=False, default=None),
        ParameterSchema(name="crop", type="string", description="Crop grown on plot", required=False, default=None),
        ParameterSchema(name="acreage", type="number", description="Plot size in acres", required=False, default=None),
        ParameterSchema(name="sowing_date", type="string", description="Sowing date YYYY-MM-DD", required=False, default=None),
        ParameterSchema(name="soil_type", type="string", description="Soil type", required=False, default=None),
        ParameterSchema(name="irrigation_type", type="string", description="Irrigation method", required=False, default=None),
        ParameterSchema(name="plot_budget", type="number", description="Plot budget in INR", required=False, default=None),
    ],
    handler=update_farm_memory,
    ui_card_type="farm_memory",
    requires_confirmation=False,
)

registry.register(
    name="get_farm_memory",
    category="memory",
    description="Retrieve saved farmer profile, preferences, location, plots, crops, acreage, sowing dates, budgets, and farming history.",
    parameters=[
        ParameterSchema(name="crop", type="string", description="Optional crop filter", required=False, default=None),
    ],
    handler=get_farm_memory,
    ui_card_type="farm_memory",
    requires_confirmation=False,
)

registry.register(
    name="delete_farm_memory",
    category="memory",
    description="Delete a saved farm plot, clear a profile field (budget/location/name), or reset farm profile memory.",
    parameters=[
        ParameterSchema(name="target_type", type="string", description="'plot', 'field', or 'all_profile'", required=False, default="plot"),
        ParameterSchema(name="plot_name", type="string", description="Plot name to delete", required=False, default=None),
        ParameterSchema(name="crop", type="string", description="Crop plot to delete", required=False, default=None),
        ParameterSchema(name="clear_field", type="string", description="Profile field to clear ('budget', 'location', 'name', 'language', 'preferences')", required=False, default=None),
    ],
    handler=delete_farm_memory,
    ui_card_type="farm_memory",
    requires_confirmation=False,
)
