import os
import re
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple
import httpx
from pydantic import BaseModel, Field

from .tools.registry import registry, ToolExecutionResult
from .tools.expense_parser import (
    extract_multiple_expenses,
    parse_transaction_date,
    extract_crop_from_text,
    _match_item_and_category,
)
from .tools.sales_parser import (
    parse_sale_utterance,
    extract_buyer_name,
    extract_quantity,
    extract_unit_price,
    is_household_utterance,
)
from .tools.farm_memory import (
    parse_farm_memory_utterance,
    _extract_plot_name,
)
from .tools.dashboard_nav import resolve_date_range
from .gemini_service import (
    is_gemini_configured,
    get_gemini_model,
    extract_intent_with_gemini,
    synthesize_grounded_response_with_gemini,
)

logger = logging.getLogger("vivasayi.llm")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434" if os.path.exists("/.dockerenv") else "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "5.0"))


class SessionContext(BaseModel):
    session_id: str = "default"
    last_crop: Optional[str] = None
    last_district: Optional[str] = None
    last_growth_stage: Optional[str] = None
    last_advisory_query: Optional[str] = None
    pending_advisory_slot: Optional[str] = None  # "crop" | "location" | "growth_stage"
    pending_action: Optional[Dict[str, Any]] = None  # Two-step confirmation for financial writes
    pending_location_confirmation: Optional[Dict[str, Any]] = None  # Disambiguation for locations like Attur
    pending_expense_clarification: Optional[Dict[str, Any]] = None  # Clarification for ambiguous expense slots
    saved_plots: List[Dict[str, Any]] = []
    active_language: str = "ta"
    active_view: str = "overview"
    active_filters: Dict[str, Any] = {
        "date_range": "30d",
        "days": 30,
        "crop": None,
        "district": None,
        "category": None,
        "payment_status": None,
    }
    history: List[Dict[str, str]] = []

    def hydrate_from_farm_memory(self) -> None:
        """Load persisted farmer profile and plot context from SQLite without inventing missing fields."""
        from . import db
        memory = db.get_full_farm_memory()
        prof = memory.get("profile", {})
        plots = memory.get("plots", [])
        self.saved_plots = plots
        if prof.get("location_name") or prof.get("district"):
            self.last_district = prof.get("location_name") or prof.get("district")
        if prof.get("preferred_language"):
            self.active_language = prof["preferred_language"]
        if plots and not self.last_crop:
            for p in plots:
                if p.get("crop"):
                    self.last_crop = p["crop"]
                    break

    def get_saved_acreage(self, crop: Optional[str]) -> Optional[float]:
        """Return persisted plot acreage matching crop (if any), else None."""
        if not self.saved_plots:
            return None
        if crop:
            for p in self.saved_plots:
                if (p.get("crop") or "").lower() == crop.lower() and p.get("acreage") is not None:
                    return float(p["acreage"])
        if len(self.saved_plots) == 1 and self.saved_plots[0].get("acreage") is not None:
            return float(self.saved_plots[0]["acreage"])
        return None

    def update_crop(self, crop: Optional[str]):
        if crop:
            self.last_crop = crop

    def update_district(self, district: Optional[str]):
        if district:
            self.last_district = district

    def update_growth_stage(self, stage: Optional[str]):
        if stage:
            self.last_growth_stage = stage

    def clear_pending_action(self):
        self.pending_action = None

    def clear_pending_advisory(self):
        self.pending_advisory_slot = None

    def clear_pending_location(self):
        self.pending_location_confirmation = None

    def clear_pending_expense_clarification(self):
        self.pending_expense_clarification = None


class IntentExtractionResult(BaseModel):
    intent: str
    tool_name: Optional[str] = None
    arguments: Dict[str, Any] = {}
    is_confirmation_response: bool = False
    confirmation_action: Optional[str] = None  # "confirm" | "cancel"
    confidence: float = 1.0
    provider: str = "rule_engine"  # "ollama" or "rule_engine"
    raw_response: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)


# -- Number words in Tamil to digits --
TAMIL_NUMBERS = {
    "ஒன்று": 1, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
    "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7,
    "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10, "இருபது": 20, "ஐம்பது": 50, "நூறு": 100,
    "ஆயிரம்": 1000,
}


def _extract_amount(text: str) -> Optional[float]:
    """Extract financial currency amount from utterance."""
    # Check for direct digits like 15000, 15,000, 2500.50
    m = re.search(r'(?:₹|rs\.?|inr|ரூபாய்|ரூ\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:₹|rs\.?|inr|ரூபாய்|ரூ\.?|ஆயிரம்)?', text, re.I)
    if m:
        num_str = m.group(1).replace(",", "")
        try:
            val = float(num_str)
            # If followed by 'ஆயிரம்' (thousand)
            if "ஆயிரம்" in text and val < 1000:
                val *= 1000
            if "லட்சம்" in text:
                val *= 100000
            return val
        except ValueError:
            pass
    return None


def _extract_acreage(text: str) -> Optional[float]:
    """Extract land acreage from utterance."""
    # Look for digits before acre / ஏக்கர்
    m = re.search(r'(\d+(?:\.\d+)?)\s*(?:acre|acres|ஏக்கர்|ஏக்)', text, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    # Tamil words like ஒரு ஏக்கர், இரண்டு ஏக்கர்
    for word, num in TAMIL_NUMBERS.items():
        if f"{word} ஏக்கர்" in text:
            return float(num)
    if "அரை ஏக்கர்" in text or "half acre" in text.lower():
        return 0.5
    if "கால் ஏக்கர்" in text or "quarter acre" in text.lower():
        return 0.25
    return None


def _extract_crop(text: str, context: SessionContext) -> Optional[str]:
    """Extract crop name from text or fallback to session context."""
    return extract_crop_from_text(text) or context.last_crop


MARKET_PLACE_ALIASES = {
    "oddanchatram": "Oddanchatram", "ஒட்டன்சத்திரம்": "Oddanchatram",
    "koyambedu": "Koyambedu", "கோயம்பேடு": "Koyambedu",
    "paravai": "Paravai", "பரவை": "Paravai",
    "rajapalayam": "Rajapalayam", "ராஜபாளையம்": "Rajapalayam",
    "tindivanam": "Tindivanam", "திண்டிவனம்": "Tindivanam",
    "udumalpet": "Udumalpet", "உடுமலைப்பேட்டை": "Udumalpet",
    "kumbakonam": "Kumbakonam", "கும்பகோணம்": "Kumbakonam",
    "madurai": "Madurai", "மதுரை": "Madurai",
    "erode": "Erode", "ஈரோடு": "Erode",
    "salem": "Salem", "சேலம்": "Salem",
    "thanjavur": "Thanjavur", "தஞ்சாவூர்": "Thanjavur",
    "trichy": "Trichy", "tiruchirappalli": "Trichy", "திருச்சி": "Trichy",
    "dindigul": "Dindigul", "திண்டுக்கல்": "Dindigul",
    "tiruppur": "Tiruppur", "திருப்பூர்": "Tiruppur",
    "theni": "Theni", "தேனி": "Theni",
    "perambalur": "Perambalur", "பெரம்பலூர்": "Perambalur",
    "attur": "Attur", "ஆத்தூர்": "Attur",
}


def _extract_market_and_district(text: str) -> tuple:
    """Extract explicit market and district names spoken in the current utterance."""
    from .tools.weather_geo import TAMIL_NADU_GAZETTEER
    t = text.lower().strip()
    market_match = None
    for m_key, m_val in MARKET_PLACE_ALIASES.items():
        if m_key in t:
            market_match = m_val
            break

    district_match = None
    sorted_places = sorted(TAMIL_NADU_GAZETTEER.keys(), key=lambda x: len(x), reverse=True)
    for place in sorted_places:
        if place in t:
            district_match = TAMIL_NADU_GAZETTEER[place]["district"]
            break

    return market_match, district_match


def _extract_location(text: str, context: SessionContext) -> Optional[str]:
    """Extract Tamil Nadu village, taluk, town or district from text, or fallback to context."""
    from .tools.weather_geo import TAMIL_NADU_GAZETTEER, AMBIGUOUS_LOCATIONS
    t = text.lower().strip()

    # 1. Check ambiguous locations first (e.g. Attur, Ambur)
    for amb_key in AMBIGUOUS_LOCATIONS:
        if amb_key in t:
            return amb_key

    # 2. Check rich Tamil Nadu Gazetteer (villages, taluks, districts)
    # Check longer place names first to avoid partial substring matching
    sorted_places = sorted(TAMIL_NADU_GAZETTEER.keys(), key=lambda x: len(x), reverse=True)
    for place in sorted_places:
        if place in t:
            return TAMIL_NADU_GAZETTEER[place]["name_en"]

    return context.last_district


def _extract_district(text: str, context: SessionContext) -> Optional[str]:
    """Extract canonical English Tamil Nadu district name from text or fallback to context."""
    from .tools.weather_geo import TAMIL_NADU_GAZETTEER
    t = text.lower().strip()
    sorted_places = sorted(TAMIL_NADU_GAZETTEER.keys(), key=lambda x: len(x), reverse=True)
    for place in sorted_places:
        if place in t:
            return TAMIL_NADU_GAZETTEER[place]["district"]
    return context.last_district


def _extract_growth_stage(text: str, context: SessionContext) -> Optional[str]:
    """Extract crop growth stage from text or fallback to context."""
    from .rag import normalize_growth_stage
    stage = normalize_growth_stage(text)
    if stage:
        return stage
    return context.last_growth_stage


class SemanticRuleExtractor:
    """
    Deterministic semantic NLU intent & parameter parser for Tamil, English, and Tanglish.
    Operates with zero latency and requires zero configuration.
    """
    @staticmethod
    def parse(text: str, context: SessionContext) -> IntentExtractionResult:
        t = text.strip().lower()

        # Helper matching functions that work across Tamil Unicode and English
        def has_any(keywords: List[str]) -> bool:
            return any(k.lower() in t for k in keywords)

        # 0. Check for pending location disambiguation (e.g. Attur in Salem vs Kanniyakumari)
        if context.pending_location_confirmation:
            pending_loc = context.pending_location_confirmation
            orig_query = pending_loc.get("query", "Attur")
            candidates = pending_loc.get("candidates", [])
            matched_district = None
            for cand in candidates:
                d_en = cand.get("district", "").lower()
                d_ta = cand.get("desc_ta", "").lower()
                if d_en in t or d_ta in t or any(w.lower() in t for w in d_en.split()):
                    matched_district = cand.get("district")
                    break

            # Direct speech district mappings
            if not matched_district:
                if has_any(["சேலம்", "salem"]):
                    matched_district = "Salem"
                elif has_any(["கன்னியாகுமரி", "குமரி", "kanniyakumari"]):
                    matched_district = "Kanniyakumari"
                elif has_any(["செங்கல்பட்டு", "chengalpattu"]):
                    matched_district = "Chengalpattu"
                elif has_any(["திருப்பத்தூர்", "tirupattur"]):
                    matched_district = "Tirupattur"
                elif has_any(["சென்னை", "chennai"]):
                    matched_district = "Chennai"

            if matched_district:
                context.clear_pending_location()
                return IntentExtractionResult(
                    intent="get_weather",
                    tool_name="get_weather",
                    arguments={"location": orig_query, "selected_district": matched_district},
                    provider="rule_engine",
                )

        # 0B. Check for pending expense ambiguity clarification
        if context.pending_expense_clarification:
            pending_exp = context.pending_expense_clarification
            entries = list(pending_exp.get("entries", []))
            ambiguous = list(pending_exp.get("ambiguous", []))
            if ambiguous:
                current_amb = dict(ambiguous.pop(0))
                missing_slot = pending_exp.get("missing_slot")
                if missing_slot == "expense_amount":
                    amt = _extract_amount(text)
                    if amt is not None:
                        entries.append({
                            "tx_type": "expense",
                            "item": current_amb.get("item", "பொது செலவு"),
                            "amount": round(float(amt), 2),
                            "category": current_amb.get("category", "general"),
                            "crop": current_amb.get("crop") or context.last_crop,
                            "transaction_date": current_amb.get("transaction_date"),
                        })
                        context.clear_pending_expense_clarification()
                        return IntentExtractionResult(
                            intent="record_expenses_batch",
                            tool_name="record_expenses_batch",
                            arguments={"entries": entries, "ambiguous": ambiguous},
                            provider="rule_engine",
                        )
                elif missing_slot == "expense_item":
                    item_lbl, cat = _match_item_and_category(text)
                    if not item_lbl:
                        item_lbl = text.strip()
                        cat = "general"
                    entries.append({
                        "tx_type": "expense",
                        "item": item_lbl,
                        "amount": float(current_amb.get("amount", 0)),
                        "category": cat or "general",
                        "crop": extract_crop_from_text(text) or current_amb.get("crop") or context.last_crop,
                        "transaction_date": current_amb.get("transaction_date"),
                    })
                    context.clear_pending_expense_clarification()
                    return IntentExtractionResult(
                        intent="record_expenses_batch",
                        tool_name="record_expenses_batch",
                        arguments={"entries": entries, "ambiguous": ambiguous},
                        provider="rule_engine",
                    )

        # 0C. Check for pending multi-turn advisory slot-filling!
        if context.pending_advisory_slot:
            slot = context.pending_advisory_slot
            slot_filled = False
            if slot == "crop":
                crop = _extract_crop(text, context)
                if crop:
                    context.update_crop(crop)
                    context.pending_advisory_slot = None
                    slot_filled = True
            elif slot == "location":
                loc = _extract_district(text, context)
                if loc:
                    context.update_district(loc)
                    context.pending_advisory_slot = None
                    slot_filled = True
            elif slot == "growth_stage":
                stage = _extract_growth_stage(text, context)
                if stage:
                    context.update_growth_stage(stage)
                    context.pending_advisory_slot = None
                    slot_filled = True

            # Allow switching cleanly to a different workflow instead of trapping the farmer forever
            switched_topic = not slot_filled and has_any([
                "விலை", "சந்தை", "மார்க்கெட்", "price", "market", "mandi",
                "மழை", "வானிலை", "weather", "rain", "forecast",
                "செலவு", "வரவு", "விற்ற", "விற்பனை", "கணக்கு", "லாபம்", "நஷ்டம்", "சம்பளம்", "கூலி",
                "spent", "expense", "sold", "sale", "revenue", "profit", "loss", "budget", "delete", "undo",
                "காட்டு", "திரை", "டாஷ்போர்டு", "open", "show", "dashboard", "overview",
                "சுயவிவர", "நினைவக", "my name", "profile", "farm memory",
                "உரம் எவ்வளவு", "விளைச்சல்", "பாசனம்", "fertilizer", "yield", "water requirement", "irrigation",
                "வேண்டாம்", "ரத்து", "நிறுத்து", "cancel", "stop", "skip",
            ])

            if switched_topic:
                context.clear_pending_advisory()
            else:
                # Re-trigger crop advisory with accumulated slots
                args = {"query": context.last_advisory_query or text}
                if context.last_crop:
                    args["crop"] = context.last_crop
                if context.last_district:
                    args["location"] = context.last_district
                if context.last_growth_stage:
                    args["growth_stage"] = context.last_growth_stage

                return IntentExtractionResult(
                    intent="get_crop_advisory",
                    tool_name="get_crop_advisory",
                    arguments=args,
                    provider="rule_engine",
                )

        # 1. Check for confirmation responses when an action is pending!
        if context.pending_action:
            if has_any(["ஆம்", "சரி", "சேமி", "பதிவு செய்", "ஆமாம்", "yes", "confirm", "proceed", "save", "yeah", "yup", "ok", "okay"]):
                return IntentExtractionResult(
                    intent="confirmation_response",
                    is_confirmation_response=True,
                    confirmation_action="confirm",
                    provider="rule_engine",
                )
            if has_any(["வேண்டாம்", "ரத்து", "நில்", "நிறுத்து", "தவறு", "no", "cancel", "stop", "don't", "dont", "abort", "nah"]):
                return IntentExtractionResult(
                    intent="confirmation_response",
                    is_confirmation_response=True,
                    confirmation_action="cancel",
                    provider="rule_engine",
                )

        # High-confidence spoken workflow phrases must win over broad crop and
        # farm-memory vocabulary. These routes are intentionally narrow and
        # preserve all writes behind the registry confirmation gate.
        if has_any(["show my recent farm activities", "show recent farm activities", "farm activity history", "farm diary history"]):
            return IntentExtractionResult(
                intent="get_farm_activities", tool_name="get_farm_activities",
                arguments={"limit": 5}, provider="rule_engine",
            )

        if has_any(["log that", "record that", "completed paddy weeding", "completed weeding", "farm diary entry"]):
            return IntentExtractionResult(
                intent="log_farm_activity", tool_name="log_farm_activity",
                arguments={"activity": text, "crop": _extract_crop(text, context)}, provider="rule_engine",
            )

        if has_any(["financial summary", "farm financial summary", "farm accounts summary"]):
            return IntentExtractionResult(
                intent="get_financial_summary", tool_name="get_financial_summary",
                arguments={"days": 30}, provider="rule_engine",
            )

        if has_any(["analyze profit", "analyse profit", "profit and break-even", "profit and loss", "break-even for my"]):
            crop = extract_crop_from_text(text) or context.last_crop
            return IntentExtractionResult(
                intent="analyze_farm_profit", tool_name="analyze_farm_profit",
                arguments={"crop": crop, "chart_focus": "overview"} if crop else {"chart_focus": "overview"},
                provider="rule_engine",
            )

        if (
            has_any(["record", "received", "payment"])
            and has_any(["received from", "payment from", "received payment", "paid towards", "balance payment"])
            and _extract_amount(text) is not None
        ):
            args = {"payment_amount": _extract_amount(text), "payment_date": parse_transaction_date(text)}
            buyer = extract_buyer_name(text)
            crop = extract_crop_from_text(text)
            if buyer:
                args["buyer"] = buyer
            if crop:
                args["crop"] = crop
            return IntentExtractionResult(
                intent="record_sale_payment", tool_name="record_sale_payment",
                arguments=args, provider="rule_engine",
            )

        if has_any(["show unpaid", "show partially paid", "show pending sales", "list unpaid", "partially paid paddy sales"]):
            crop = extract_crop_from_text(text)
            args = {"limit": 25, "payment_status_filter": "unpaid_or_partial"}
            if crop:
                args["crop"] = crop
            return IntentExtractionResult(
                intent="query_sales_revenue", tool_name="query_sales_revenue",
                arguments=args, provider="rule_engine",
            )

        if has_any(["show all my", "show my", "list my"]) and has_any(["expense", "expenses"]):
            crop = extract_crop_from_text(text)
            return IntentExtractionResult(
                intent="query_expenses", tool_name="query_expenses",
                arguments={"limit": 25, **({"crop": crop} if crop else {})}, provider="rule_engine",
            )

        if has_any(["leaf blast", "blast disease", "source-grounded advice", "source grounded advice"]):
            crop = _extract_crop(text, context)
            location = _extract_district(text, context)
            stage = _extract_growth_stage(text, context)
            args = {"query": text}
            if crop:
                args["crop"] = crop
            if location:
                args["location"] = location
            if stage:
                args["growth_stage"] = stage
            return IntentExtractionResult(
                intent="get_crop_advisory", tool_name="get_crop_advisory",
                arguments=args, provider="rule_engine",
            )

        if (
            not is_household_utterance(text)
            and _extract_amount(text) is not None
            and has_any(["i spent", "spent ", "record one farm", "farm expense"])
        ):
            parsed_batch = extract_multiple_expenses(text, session_crop=context.last_crop)
            return IntentExtractionResult(
                intent="record_expenses_batch", tool_name="record_expenses_batch",
                arguments={"entries": parsed_batch["entries"], "ambiguous": parsed_batch["ambiguous"]},
                provider="rule_engine",
            )

        # 1A-Memory. Persistent Farm Memory: Delete, Retrieve, Collect, Update & Correct
        has_memory_target = has_any([
            "சுயவிவர", "நினைவக", "பண்ணை விவர", "வயல்", "தோட்டம்", "பட்ஜெட்",
            "என் பெய", "பெயரை", "என் ஊ", "ஊரை", "என் மாவட்ட", "மாவட்டத்தை",
            "இயற்கை விவசாயம் பிடிக்கும்", "farm profile", "profile", "farm memory",
            "my plots", "plot", "field", "budget", "my name", "my location",
            "my district", "my village", "my place", "my town", "my language", "preferred language",
            "remember", "what do you remember", "farming history", "சாகுபடி வரலாறு",
            "prefer organic", "prefer drip", "language preference", "saved farm", "my preferences",
        ])

        # Delete / clear farm profile, field, or plot
        if has_memory_target and has_any(["நீக்கு", "அழி", "delete", "remove", "clear", "reset"]):
            plot_nm = _extract_plot_name(text)
            explicit_crop = extract_crop_from_text(text)
            if has_any(["சுயவிவர", "நினைவக", "profile", "farm memory"]):
                return IntentExtractionResult(
                    intent="delete_farm_memory",
                    tool_name="delete_farm_memory",
                    arguments={"target_type": "all_profile"},
                    provider="rule_engine",
                )
            if has_any(["பட்ஜெட்", "budget"]) and not plot_nm:
                return IntentExtractionResult(
                    intent="delete_farm_memory",
                    tool_name="delete_farm_memory",
                    arguments={"target_type": "field", "clear_field": "budget"},
                    provider="rule_engine",
                )
            if has_any(["ஊர்", "ஊரை", "மாவட்டம்", "மாவட்டத்தை", "location", "district", "village"]) and not plot_nm:
                return IntentExtractionResult(
                    intent="delete_farm_memory",
                    tool_name="delete_farm_memory",
                    arguments={"target_type": "field", "clear_field": "location"},
                    provider="rule_engine",
                )
            if has_any(["பெயர்", "பெயரை", "name"]) and not plot_nm:
                return IntentExtractionResult(
                    intent="delete_farm_memory",
                    tool_name="delete_farm_memory",
                    arguments={"target_type": "field", "clear_field": "name"},
                    provider="rule_engine",
                )
            return IntentExtractionResult(
                intent="delete_farm_memory",
                tool_name="delete_farm_memory",
                arguments={"target_type": "plot", "plot_name": plot_nm, "crop": explicit_crop},
                provider="rule_engine",
            )

        # Retrieve farm profile / plots / history
        is_memory_query = (
            has_any([
                "என் பண்ணை விவர", "என் சுயவிவர", "என் வயல் விவர", "என்ன நினைவில்",
                "பண்ணை நினைவகம்", "சாகுபடி வரலாறு", "my farm profile", "show farm profile",
                "what do you remember", "show my plots", "list my plots", "saved farm",
                "farming history", "show my farm", "my preferences", "who am i",
            ])
            or (has_any(["வயல்", "தோட்டம்", "சுயவிவர", "profile", "plots"]) and has_any(["காட்டு", "என்ன", "show", "list", "what"]))
        )
        if is_memory_query:
            explicit_crop = extract_crop_from_text(text)
            return IntentExtractionResult(
                intent="get_farm_memory",
                tool_name="get_farm_memory",
                arguments={"crop": explicit_crop} if explicit_crop else {},
                provider="rule_engine",
            )

        # Collect / update / correct farmer profile, preferences, or plots
        is_memory_write = (
            has_any([
                "என் பெய", "my name is", "call me", "என் ஊ", "my location",
                "my district", "my village", "i am from", "i'm from",
                "பண்ணை பட்ஜெட்", "seasonal budget", "set budget", "நினைவில் கொள்",
                "நினைவில் வை", "remember that", "prefer organic", "prefer drip", "பிடிக்கும்",
            ])
            or (has_memory_target and not has_any(["செலவு", "விற்றேன்", "வித்தேன்", "விலை", "மழை", "வானிலை", "நோய்", "பூச்சி", "expense", "spent", "sold", "sale", "price", "weather", "rain", "pest", "disease"]))
            or (bool(_extract_plot_name(text)) and (has_any(["ஏக்கர்", "acre", "விதைத்தேன்", "planted", "sowing", "பட்ஜெட்", "budget", "மாற்று", "திருத்து", "சேர்", "add", "update", "change", "set"])))
        )
        if is_memory_write:
            parsed_mem = parse_farm_memory_utterance(text)
            # Clean empty preferences dict if none matched
            if not parsed_mem.get("preferences"):
                parsed_mem.pop("preferences", None)
            return IntentExtractionResult(
                intent="update_farm_memory",
                tool_name="update_farm_memory",
                arguments=parsed_mem,
                provider="rule_engine",
            )

        # 1B. Undo bookkeeping action
        if has_any(["திரும்பப் பெறு", "திரும்பப்பெறு", "முந்தையதை ரத்து", "கடைசி மாற்றத்தை", "undo", "revert"]):
            return IntentExtractionResult(
                intent="undo_bookkeeping",
                tool_name="undo_bookkeeping",
                arguments={},
                provider="rule_engine",
            )

        # 1B-Nav. Voice Dashboard View Navigation, Filtering & Date-Range Switching
        nav_view_patterns = {
            "overview": [
                "முகப்பு", "ஓவர்வியூ", "சுருக்கம்", "முதல் பக்கம்", "டேஷ்போர்டு",
                "overview", "dashboard", "home view", "home screen", "go home", "open home",
            ],
            "advisory": [
                "பயிர் ஆலோசனை", "ஆலோசனை பக்கம்", "ஆலோசனை டேப்", "advisory view",
                "advisory tab", "crop advisory view", "open advisory", "go to advisory",
                "open crop advisory", "show advisory",
            ],
            "weather": [
                "வானிலை பக்கம்", "வானிலை டேப்", "வானிலை திரை", "weather view",
                "weather tab", "open weather", "go to weather", "show weather view",
            ],
            "market": [
                "சந்தை பக்கம்", "மார்க்கெட் பக்கம்", "சந்தை டேப்", "சந்தை திரை",
                "market view", "mandi view", "market tab", "open market", "go to market",
                "show market view", "open mandi",
            ],
            "expenses": [
                "செலவு பக்கம்", "செலவுகள் பக்கம்", "செலவு டேப்", "expenses view",
                "expense view", "expenses tab", "expense tab", "open expenses",
                "go to expenses", "show expenses view", "open expense",
            ],
            "revenue": [
                "வருவாய் பக்கம்", "விற்பனை பக்கம்", "வருவாய் டேப்", "விற்பனை டேப்",
                "revenue view", "sales view", "revenue tab", "sales tab",
                "open revenue", "go to revenue", "open sales", "go to sales",
                "show revenue view", "show sales view",
            ],
            "profit": [
                "லாபம் பக்கம்", "லாப நஷ்டம் பக்கம்", "லாப டேப்", "profit view",
                "profit tab", "open profit", "go to profit", "profit and loss view",
                "show profit view", "open profit and loss",
            ],
        }
        matched_nav_view = None
        for v_key, v_phrases in nav_view_patterns.items():
            if has_any(v_phrases):
                matched_nav_view = v_key
                break

        explicit_date_range = None
        explicit_days = None
        if has_any(["கடந்த 7 நாட்கள்", "7 நாட்கள்", "இந்த வாரம்", "last 7 days", "past 7 days", "last week", "this week", "7 days"]):
            explicit_date_range, explicit_days = "7d", 7
        elif has_any(["கடந்த 90 நாட்கள்", "90 நாட்கள்", "இந்த பருவம்", "காலாண்டு", "last 90 days", "90 days", "this quarter", "this season"]):
            explicit_date_range, explicit_days = "90d", 90
        elif has_any(["எல்லா நாட்களும்", "அனைத்து நாட்களும்", "முழு கணக்கு", "all time", "lifetime"]):
            explicit_date_range, explicit_days = "all", None
        elif has_any(["கடந்த 30 நாட்கள்", "30 நாட்கள்", "இந்த மாதம்", "last 30 days", "30 days", "this month"]):
            explicit_date_range, explicit_days = "30d", 30
        elif has_any(["இன்றைய", "today only", "for today"]) or (has_any(["இன்று", "today"]) and has_any(["வடிகட்டு", "மட்டும்", "காட்டு", "filter", "show"])):
            explicit_date_range, explicit_days = "today", 1

        is_clear_filter = has_any([
            "clear filter", "clear filters", "reset filter", "reset filters",
            "remove filter", "வடிகட்டி நீக்கு", "வடிகட்டியை நீக்கு", "எல்லாம் காட்டு",
        ])
        is_explicit_filter = has_any([
            "filter by", "filter ", "show only", "only ", "வடிகட்டு", "மட்டும் காட்டு", "மட்டும்",
        ])
        has_write_or_direct_action = has_any([
            "வாங்கினேன்", "செலவு செய்தேன்", "செலவாச்சு", "கொடுத்தேன்", "விற்றேன்", "வித்தேன்",
            "spent", "bought", "paid", "sold", "நினைவில்", "remember", "delete", "நீக்கு", "அழி",
            "உரம்", "fertilizer", "மழை", "rain", "வானிலை", "weather", "forecast",
            "பூச்சி", "pest", "நோய்", "disease",
        ])

        if matched_nav_view or is_clear_filter or ((explicit_date_range or is_explicit_filter) and not has_write_or_direct_action):
            target_view = matched_nav_view or context.active_view or "overview"
            cur = dict(context.active_filters or {})
            explicit_crop = extract_crop_from_text(text)
            explicit_dist = _extract_district(text, SessionContext()) if any(p in t for p in ["thanjavur", "madurai", "coimbatore", "salem", "trichy", "erode", "தஞ்சாவூர்", "மதுரை", "கோவை", "சேலம்", "திருச்சி", "ஈரோடு", "pollachi", "oddanchatram", "ottanchathiram", "attur"]) else None
            unpaid_flag = "unpaid_or_partial" if has_any(["unpaid only", "பாக்கி மட்டும்", "பாக்கி உள்ளவை மட்டும்"]) else None

            if not matched_nav_view and explicit_date_range and target_view == "overview" and has_any(["செலவு", "expense", "expenses"]):
                target_view = "expenses"
            elif not matched_nav_view and explicit_date_range and target_view == "overview" and has_any(["விற்பனை", "வருவாய்", "sales", "revenue"]):
                target_view = "revenue"
            elif not matched_nav_view and explicit_date_range and target_view == "overview" and has_any(["லாபம்", "profit"]):
                target_view = "profit"
            elif not matched_nav_view and unpaid_flag and target_view == "overview":
                target_view = "revenue"

            nav_args: Dict[str, Any] = {
                "view": target_view,
                "clear_filters": is_clear_filter,
            }
            if not is_clear_filter:
                if explicit_crop:
                    nav_args["crop"] = explicit_crop
                elif cur.get("crop") and not matched_nav_view:
                    nav_args["crop"] = cur.get("crop")

                if explicit_dist:
                    nav_args["district"] = explicit_dist
                elif cur.get("district") and not matched_nav_view:
                    nav_args["district"] = cur.get("district")

                if explicit_date_range:
                    nav_args["date_range"] = explicit_date_range
                    if explicit_days is not None:
                        nav_args["days"] = explicit_days
                elif cur.get("date_range"):
                    nav_args["date_range"] = cur.get("date_range")
                    if cur.get("days") is not None:
                        nav_args["days"] = cur.get("days")

                if unpaid_flag:
                    nav_args["payment_status"] = unpaid_flag

            return IntentExtractionResult(
                intent="navigate_dashboard",
                tool_name="navigate_dashboard",
                arguments=nav_args,
                provider="rule_engine",
            )

        # 1C. Delete expense entry
        if (
            has_any(["நீக்கு", "அழி", "delete expense", "remove expense", "delete last", "delete entry", "remove last"])
            or (
                has_any(["delete", "remove"])
                and (has_any(["செலவு", "பதிவ", "expense", "expenses", "entry", "last"]) or _match_item_and_category(text)[0] is not None)
            )
        ):
            args: Dict[str, Any] = {}
            id_m = re.search(r'(?:#|id\s*|எண்\s*)(\d+)', t, re.I)
            if id_m:
                args["expense_id"] = int(id_m.group(1))
            else:
                item_lbl, cat = _match_item_and_category(text)
                if item_lbl:
                    args["item_match"] = item_lbl.split("(")[0].strip()
            return IntentExtractionResult(
                intent="delete_expense",
                tool_name="delete_expense",
                arguments=args,
                provider="rule_engine",
            )

        # 1D-0. Correct / edit farm sale entry (check before expense edit!)
        if has_any(["விற்பனை", "sale"]) and has_any(["மாற்று", "மாத்து", "திருத்து", "edit", "correct", "update", "change"]):
            args = {}
            id_m = re.search(r'(?:#|id\s*|எண்\s*)(\d+)', t, re.I)
            if id_m:
                args["sale_id"] = int(id_m.group(1))
            else:
                buyer_m = extract_buyer_name(text)
                if buyer_m:
                    args["buyer_match"] = buyer_m
                crop_m = extract_crop_from_text(text)
                if crop_m:
                    args["crop_match"] = crop_m

            q_val, _ = extract_quantity(text)
            if q_val is not None:
                args["quantity_value"] = q_val

            up = extract_unit_price(text)
            if up is not None:
                args["unit_price"] = up

            amt = _extract_amount(text)
            if has_any(["பெற்ற", "received", "paid"]):
                if amt is not None:
                    args["received_amount"] = amt
            elif has_any(["விலை", "price", "rate"]) and up is None and amt is not None:
                args["unit_price"] = amt
            elif amt is not None and up is None and q_val is None:
                args["total_amount"] = amt

            if any(k in t for k in ["நேற்று", "நேத்து", "yesterday", "முந்தாநேற்று", "இன்று", "today"]) or re.search(r'\d{1,4}[/-]\d{1,2}[/-]\d{2,4}', text):
                args["sale_date"] = parse_transaction_date(text)

            return IntentExtractionResult(
                intent="correct_sale",
                tool_name="correct_sale",
                arguments=args,
                provider="rule_engine",
            )

        # 1D. Correct / edit expense entry
        if (
            has_any(["மாற்று", "மாத்து", "திருத்து", "edit expense", "correct expense", "update expense", "change last", "correct last", "change amount"])
            or (
                has_any(["change", "correct", "edit", "update"])
                and _match_item_and_category(text)[0] is not None
                and _extract_amount(text) is not None
            )
        ):
            args = {}
            id_m = re.search(r'(?:#|id\s*|எண்\s*)(\d+)', t, re.I)
            if id_m:
                args["expense_id"] = int(id_m.group(1))
            else:
                item_lbl, _ = _match_item_and_category(text)
                if item_lbl:
                    args["item_match"] = item_lbl.split("(")[0].strip()

            amt = _extract_amount(text)
            if amt is not None:
                args["amount"] = amt

            if any(k in t for k in ["நேற்று", "நேத்து", "yesterday", "முந்தாநேற்று", "இன்று", "today"]) or re.search(r'\d{1,4}[/-]\d{1,2}[/-]\d{2,4}', text):
                args["transaction_date"] = parse_transaction_date(text)

            explicit_crop = extract_crop_from_text(text)
            if explicit_crop:
                args["crop"] = explicit_crop

            return IntentExtractionResult(
                intent="correct_expense",
                tool_name="correct_expense",
                arguments=args,
                provider="rule_engine",
            )

        # 1E. Household Finance Isolation (strictly separate from farm finances!)
        if is_household_utterance(text):
            if has_any(["பட்டியல்", "காட்டு", "எவ்வளவு", "கணக்கு", "show", "list", "summary", "how much", "total", "balance"]):
                return IntentExtractionResult(
                    intent="query_household_finances",
                    tool_name="query_household_finances",
                    arguments={"limit": 20},
                    provider="rule_engine",
                )
            amt = _extract_amount(text)
            if amt is not None:
                item_lbl = "வீட்டு மளிகை / செலவு"
                if has_any(["மளிகை", "grocery", "groceries"]):
                    item_lbl = "மளிகை சாமான் (Groceries)"
                elif has_any(["பள்ளி", "school"]):
                    item_lbl = "பள்ளி கட்டணம் (School Fee)"
                elif has_any(["மருத்துவ", "medical"]):
                    item_lbl = "மருத்துவ செலவு (Medical)"
                elif has_any(["வாடகை", "rent"]):
                    item_lbl = "வீட்டு வாடகை (House Rent)"
                return IntentExtractionResult(
                    intent="record_household_expense",
                    tool_name="record_household_expense",
                    arguments={
                        "item": item_lbl,
                        "amount": amt,
                        "category": "household",
                        "transaction_date": parse_transaction_date(text),
                    },
                    provider="rule_engine",
                )

        # 1F. Partial / Balance Sale Payment Received (without creating a new sale!)
        is_payment_collection = (
            has_any(["பாக்கி பணம்", "பாக்கி தொகை", "வரவேண்டிய பணம்", "பணம் வந்தது", "பணம் தந்தார்", "payment from", "paid towards", "partial payment", "balance payment", "gave balance", "paid balance", "collected balance", "received payment"])
            and not has_any(["வித்தேன்", "விற்றேன்", "sold"])
        )
        if is_payment_collection:
            amt = _extract_amount(text)
            if amt is not None:
                args = {
                    "payment_amount": amt,
                    "payment_date": parse_transaction_date(text),
                }
                id_m = re.search(r'(?:#|id\s*|எண்\s*)(\d+)', t, re.I)
                if id_m:
                    args["sale_id"] = int(id_m.group(1))
                buyer_m = extract_buyer_name(text)
                if buyer_m:
                    args["buyer"] = buyer_m
                crop_m = extract_crop_from_text(text)
                if crop_m:
                    args["crop"] = crop_m
                return IntentExtractionResult(
                    intent="record_sale_payment",
                    tool_name="record_sale_payment",
                    arguments=args,
                    provider="rule_engine",
                )

        # 1G. Unpaid Sales & Historical Revenue Queries
        is_revenue_query = has_any([
            "பாக்கி விற்பனை", "நிலுவை பாக்கி", "பணம் வர வேண்டியது", "வர வேண்டிய பணம்",
            "கடன் விற்பனை", "விற்பனை பட்டியல்", "விற்பனை வரலாறு", "மொத்த வருவாய்",
            "வருவாய் பட்டியல்", "வருவாய் காட்டு", "யார் பணம் தரணும்",
            "unpaid sales", "pending payments", "who owes", "outstanding balance",
            "sales history", "revenue table", "revenue summary", "sales report",
            "show sales", "list sales",
        ])
        if is_revenue_query:
            args: Dict[str, Any] = {"limit": 25}
            if has_any(["பாக்கி", "நிலுவை", "வர வேண்டிய", "வரவேண்டிய", "கடன்", "unpaid", "pending", "owes", "outstanding", "due"]):
                args["payment_status_filter"] = "unpaid_or_partial"
            crop_m = extract_crop_from_text(text)
            if crop_m:
                args["crop"] = crop_m
            buyer_m = extract_buyer_name(text)
            if buyer_m:
                args["buyer"] = buyer_m
            if has_any(["நேற்று", "நேத்து", "yesterday"]):
                d_yest = parse_transaction_date("yesterday")
                args["date_from"] = d_yest
                args["date_to"] = d_yest
            elif has_any(["இன்று", "இன்னைக்கு", "today"]):
                d_today = parse_transaction_date("today")
                args["date_from"] = d_today
                args["date_to"] = d_today
            elif has_any(["இந்த வாரம்", "7 நாட்கள்", "this week", "last 7 days"]):
                today_dt = datetime.now().date()
                args["date_from"] = (today_dt - timedelta(days=7)).strftime("%Y-%m-%d")
                args["date_to"] = today_dt.strftime("%Y-%m-%d")

            return IntentExtractionResult(
                intent="query_sales_revenue",
                tool_name="query_sales_revenue",
                arguments=args,
                provider="rule_engine",
            )

        # 2. Financial writes (sale or multi-expense bookkeeping) -> requires confirmation!
        # Sale patterns: வித்தேன், விற்றேன், விற்பனை, sold, sale
        if has_any(["வித்தேன்", "விற்றேன்", "விற்பனை", "விற்று", "sold", "sale", "selling"]):
            parsed_sale = parse_sale_utterance(text, session_crop=context.last_crop)
            # Use rich sales & revenue tracker whenever unit price, buyer, payment split, or credit is mentioned
            if parsed_sale["has_rich_details"]:
                sale_args = {
                    "crop": parsed_sale["crop"],
                    "quantity_value": parsed_sale["quantity_value"],
                    "quantity_unit": parsed_sale["quantity_unit"],
                    "unit_price": parsed_sale["unit_price"],
                    "total_amount": parsed_sale["total_amount"],
                    "received_amount": parsed_sale["received_amount"],
                    "buyer": parsed_sale["buyer"],
                    "sale_date": parsed_sale["sale_date"],
                }
                return IntentExtractionResult(
                    intent="record_sale",
                    tool_name="record_sale",
                    arguments=sale_args,
                    provider="rule_engine",
                )

            # Backward-compatible simple lump-sum sale path
            amount = _extract_amount(text)
            crop = _extract_crop(text, context)
            qty_match = re.search(r'(\d+\s*(?:மூட்டை|bags?|கிலோ|kg|டன்|tons?|குவிண்டால்|quintals?))', text, re.I)
            qty = qty_match.group(1) if qty_match else None

            args = {"tx_type": "sale"}
            if amount is not None:
                args["amount"] = amount
            if crop:
                args["crop"] = crop
            if qty:
                args["quantity"] = qty

            return IntentExtractionResult(
                intent="record_financial_transaction",
                tool_name="record_financial_transaction",
                arguments=args,
                provider="rule_engine",
            )

        # 2B. Expense search/filter queries (must check before write triggers!)
        is_expense_query = has_any([
            "செலவு பட்டியல்", "செலவு விவரம்", "செலவுகள்", "மொத்த செலவு",
            "எவ்வளவு செலவு", "செலவு எவ்வளவு", "செலவு காட்டு", "செலவு தேடு",
            "show expenses", "list expenses", "search expenses", "filter expenses",
            "expense table", "expense summary", "category summary", "how much spent",
            "total expenses", "expenses for", "expenses on",
        ])
        if is_expense_query:
            args = {"limit": 25}
            explicit_crop = extract_crop_from_text(text)
            if explicit_crop:
                args["crop"] = explicit_crop

            item_lbl, cat = _match_item_and_category(text)
            if cat and cat != "general":
                # If broad category word (like fertilizer/உரம்) vs specific item (like diesel/டீசல்)
                if any(k in t for k in ["டீசல்", "diesel", "யூரியா", "urea", "டிஏபி", "dap"]):
                    args["item_query"] = item_lbl.split("(")[0].strip() if item_lbl else None
                else:
                    args["category"] = cat

            if has_any(["நேற்று", "நேத்து", "yesterday"]):
                d_yest = parse_transaction_date("yesterday")
                args["date_from"] = d_yest
                args["date_to"] = d_yest
            elif has_any(["இன்று", "இன்னைக்கு", "today"]):
                d_today = parse_transaction_date("today")
                args["date_from"] = d_today
                args["date_to"] = d_today
            elif has_any(["இந்த வாரம்", "7 நாட்கள்", "this week", "last 7 days", "past week"]):
                today_dt = datetime.now().date()
                args["date_from"] = (today_dt - timedelta(days=7)).strftime("%Y-%m-%d")
                args["date_to"] = today_dt.strftime("%Y-%m-%d")

            return IntentExtractionResult(
                intent="query_expenses",
                tool_name="query_expenses",
                arguments=args,
                provider="rule_engine",
            )

        # 2C. Multi-expense bookkeeping write: வாங்கினேன், செலவு, bought, purchased, spent, paid
        if has_any(["வாங்கினேன்", "வாங்கியது", "செலவு", "செலவழித்தேன்", "கொடுத்தேன்", "bought", "purchased", "expense", "spent", "paid", "cost"]):
            parsed_batch = extract_multiple_expenses(text, session_crop=context.last_crop)
            return IntentExtractionResult(
                intent="record_expenses_batch",
                tool_name="record_expenses_batch",
                arguments={
                    "entries": parsed_batch["entries"],
                    "ambiguous": parsed_batch["ambiguous"],
                },
                provider="rule_engine",
            )

        # 3A. Deterministic Profit Engine (Crop P&L, Margin, Break-Even, Cash Flow, Proceeds Projection & Charts)
        is_profit_engine = has_any([
            "பயிர் வாரியான", "லாப நஷ்ட", "லாபம்", "நஷ்டம்", "லாப வரம்பு",
            "சமநிலை விலை", "பணப்புழக்கம்", "விற்றால் எவ்வளவு", "விற்றால்",
            "சார்ட்", "profit", "loss", "margin", "break-even", "breakeven",
            "break even", "cash flow", "cashflow", "selling proceeds",
            "proceeds", "projection", "chart", "graph",
        ])
        if is_profit_engine:
            args: Dict[str, Any] = {}
            explicit_crop = extract_crop_from_text(text)
            if explicit_crop:
                args["crop"] = explicit_crop
            elif has_any(["விற்றால்", "சமநிலை", "break", "proceeds"]) and context.last_crop:
                args["crop"] = context.last_crop

            q_val, q_unit = extract_quantity(text)
            if q_val is not None:
                args["projected_qty_value"] = q_val
                args["projected_qty_unit"] = q_unit

            acreage = _extract_acreage(text)
            if acreage is not None:
                args["projected_acreage"] = acreage

            if has_any(["பணப்புழக்கம்", "cash flow", "cashflow"]):
                args["chart_focus"] = "cash_flow"
            elif has_any(["பயிர்", "crop", "சார்ட்", "chart", "graph"]):
                args["chart_focus"] = "crop_comparison"
            else:
                args["chart_focus"] = "overview"

            if has_any(["இந்த வாரம்", "7 நாட்கள்", "this week", "last 7 days"]):
                today_dt = datetime.now().date()
                args["date_from"] = (today_dt - timedelta(days=7)).strftime("%Y-%m-%d")
                args["date_to"] = today_dt.strftime("%Y-%m-%d")

            return IntentExtractionResult(
                intent="analyze_farm_profit",
                tool_name="analyze_farm_profit",
                arguments=args,
                provider="rule_engine",
            )

        # 3B. Financial summary (accounts, varavu selavu, balance)
        if has_any(["கணக்கு", "வரவு செலவு", "மிச்சம்", "financial summary", "accounts", "balance"]):
            return IntentExtractionResult(
                intent="get_financial_summary",
                tool_name="get_financial_summary",
                arguments={"days": 30},
                provider="rule_engine",
            )

        # 4. Fertilizer calculations: உரம், யூரியா, டிஏபி, பொட்டாஷ், fertilizer, urea, dap, npk, dosage
        if has_any(["உரம்", "யூரியா", "டிஏபி", "பொட்டாஷ்", "fertilizer", "urea", "dap", "potash", "mop", "dosage"]):
            crop = _extract_crop(text, context)
            acreage = _extract_acreage(text)
            if acreage is None:
                acreage = context.get_saved_acreage(crop)
            args = {}
            if crop:
                args["crop"] = crop
            if acreage is not None:
                args["acreage"] = acreage

            return IntentExtractionResult(
                intent="calculate_fertilizer",
                tool_name="calculate_fertilizer",
                arguments=args,
                provider="rule_engine",
            )

        # 5. Weather queries: மழை, வானிலை, வெயில், காற்று, weather, rain, temperature, forecast
        if has_any(["மழை", "வானிலை", "வெயில்", "காற்று", "புயல்", "டெம்பரேச்சர்", "weather", "rain", "temperature", "forecast", "climate"]):
            loc = _extract_location(text, context)
            return IntentExtractionResult(
                intent="get_weather",
                tool_name="get_weather",
                arguments={"location": loc or "Thanjavur"},
                provider="rule_engine",
            )

        # 6. Market prices: விலை, ரேட், சந்தை, மார்க்கெட், price, rate, mandi, market
        if has_any(["விலை", "ரேட்", "சந்தை", "மார்க்கெட்", "விற்பனை விலை", "agmarknet", "price", "rate", "mandi", "market", "rates", "compare"]):
            crop = _extract_crop(text, context)
            market_name, explicit_district = _extract_market_and_district(text)
            args = {}
            if crop:
                args["crop"] = crop
            if market_name:
                args["market"] = market_name
            if explicit_district:
                args["district"] = explicit_district

            return IntentExtractionResult(
                intent="get_market_prices",
                tool_name="get_market_prices",
                arguments=args,
                provider="rule_engine",
            )

        # 7. Yield estimates: விளைச்சல், மகசூல், yield, harvest, estimate
        if has_any(["விளைச்சல்", "மகசூல்", "yield", "harvest estimate", "bags per acre"]):
            crop = _extract_crop(text, context)
            acreage = _extract_acreage(text)
            args = {}
            if crop:
                args["crop"] = crop
            if acreage is not None:
                args["acreage"] = acreage
            return IntentExtractionResult(
                intent="calculate_yield_estimate",
                tool_name="calculate_yield_estimate",
                arguments=args,
                provider="rule_engine",
            )

        # 8. Irrigation water requirement: தண்ணீர், பாசனம், நீர், water, irrigation
        if has_any(["பாசனம்", "தண்ணீர் தேவை", "நீர் தேவை", "water requirement", "irrigation"]):
            crop = _extract_crop(text, context)
            acreage = _extract_acreage(text)
            args = {}
            if crop:
                args["crop"] = crop
            if acreage is not None:
                args["acreage"] = acreage
            return IntentExtractionResult(
                intent="calculate_water_requirement",
                tool_name="calculate_water_requirement",
                arguments=args,
                provider="rule_engine",
            )

        # 9. Farm diary logging: தெளித்தேன், உழுதேன், நட்டேன், sprayed, weeded, planted, activities
        if has_any(["தெளித்தேன்", "உழுதேன்", "நட்டேன்", "களையெடுத்தேன்", "sprayed", "weeded", "planted", "plowed"]):
            crop = _extract_crop(text, context)
            return IntentExtractionResult(
                intent="log_farm_activity",
                tool_name="log_farm_activity",
                arguments={"activity": text, "crop": crop},
                provider="rule_engine",
            )

        # 10. Source-grounded Crop Advisory RAG: நோய், பூச்சி, மருந்து, புழு, கருகல், புள்ளி, அழுகல், சுருட்டு, pest, disease, symptom, advisory
        if has_any(["நோய்", "பூச்சி", "மருந்து", "புழு", "கருகல்", "புள்ளி", "அழுகல்", "சுருட்டு", "வாடல்", "வெண்கதிர்", "மஞ்சள் ஆகுது", "தீய்ந்து", "துளைப்பான்", "pest", "disease", "symptom", "spot", "spots", "yellowing", "curling", "blight", "borer", "wilt", "rot", "remedy", "advisory", "spray", "cure"]):
            crop = _extract_crop(text, context)
            loc = _extract_district(text, context)
            stage = _extract_growth_stage(text, context)
            context.last_advisory_query = text

            args = {"query": text}
            if crop:
                args["crop"] = crop
            if loc:
                args["location"] = loc
            if stage:
                args["growth_stage"] = stage

            return IntentExtractionResult(
                intent="get_crop_advisory",
                tool_name="get_crop_advisory",
                arguments=args,
                provider="rule_engine",
            )

        # 11. Sowing season / general cultivation guide: பட்டம், விதைப்பு, சாகுபடி, season, sowing
        if has_any(["பட்டம்", "விதைப்பு", "சாகுபடி", "season", "pattam", "sowing", "cultivation"]):
            crop = _extract_crop(text, context)
            args = {"topic": "sowing_season"}
            if crop:
                args["crop"] = crop
            return IntentExtractionResult(
                intent="get_crop_info",
                tool_name="get_crop_info",
                arguments=args,
                provider="rule_engine",
            )

        # Default fallback
        crop = _extract_crop(text, context)
        if crop:
            return IntentExtractionResult(
                intent="get_crop_info",
                tool_name="get_crop_info",
                arguments={"crop": crop, "topic": "general"},
                provider="rule_engine",
            )

        # Unknown intent
        return IntentExtractionResult(
            intent="unknown",
            tool_name=None,
            arguments={},
            provider="rule_engine",
        )


async def check_ollama_status() -> Tuple[bool, Optional[str]]:
    """Check if local Ollama daemon is active and responsive."""
    if not OLLAMA_BASE_URL or not OLLAMA_BASE_URL.strip():
        return False, None
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", [])]
                return True, models[0] if models else None
    except Exception:
        pass
    return False, None


async def extract_intent_with_llm(
    text: str,
    context: SessionContext,
) -> IntentExtractionResult:
    """
    Extract user intent and parameters using:
    1. Deterministic fast-path for pending confirmations, clarifications, and matched financial/memory commands.
    2. Gemini Flash (primary LLM when GEMINI_API_KEY is configured).
    3. Local Ollama LLM (fallback if available).
    4. SemanticRuleExtractor (zero-config deterministic fallback).
    NEVER allows the LLM to invent tool results or bypass financial arithmetic!
    """
    # 1. Quick check for pending confirmations, clarifications, or deterministic bookkeeping/memory/nav matches
    # Multi-expense extraction, corrections, deletes, undo & ledger queries must NEVER rely on LLM arithmetic!
    rule_res = SemanticRuleExtractor.parse(text, context)

    # Explicit sequencing works even with no cloud key. Split only strong
    # sequencing phrases (never plain "and", which is used inside batch
    # expenses) and execute a small allow-list of read-only tools.
    clauses = [
        c.strip(" ,.;")
        for c in re.split(
            r"\b(?:and then|then also|after that|also show|also tell me)\b|(?:அப்புறம்|அதற்குப் பிறகு|மேலும் காட்டு)",
            text,
            flags=re.I,
        )
        if c.strip(" ,.;")
    ]
    safe_multi_tools = {
        "get_weather", "get_market_prices", "get_crop_advisory", "get_crop_info",
        "calculate_fertilizer", "calculate_yield_estimate", "calculate_water_requirement",
        "query_expenses", "query_sales_revenue", "query_household_finances",
        "get_financial_summary", "analyze_farm_profit", "get_farm_memory",
        "get_farm_activities", "navigate_dashboard",
    }
    if 1 < len(clauses) <= 3 and not (
        context.pending_action
        or context.pending_location_confirmation
        or context.pending_advisory_slot
        or context.pending_expense_clarification
    ):
        calls = []
        for clause in clauses:
            clause_context = context.model_copy(deep=True)
            parsed = SemanticRuleExtractor.parse(clause, clause_context)
            if not parsed.tool_name or parsed.tool_name not in safe_multi_tools:
                calls = []
                break
            calls.append({"tool_name": parsed.tool_name, "arguments": parsed.arguments})
        if len(calls) > 1:
            return IntentExtractionResult(
                intent="multi_intent",
                tool_name=calls[0]["tool_name"],
                arguments=calls[0]["arguments"],
                tool_calls=calls,
                provider="rule_engine_multi",
            )
    if (
        context.pending_action
        or context.pending_location_confirmation
        or context.pending_advisory_slot
        or context.pending_expense_clarification
        or rule_res.tool_name in (
            "record_expenses_batch",
            "query_expenses",
            "correct_expense",
            "delete_expense",
            "undo_bookkeeping",
            "record_sale",
            "record_sale_payment",
            "correct_sale",
            "query_sales_revenue",
            "record_household_expense",
            "query_household_finances",
            "log_farm_activity",
            "get_farm_activities",
            "get_crop_advisory",
            "get_financial_summary",
            "analyze_farm_profit",
            "update_farm_memory",
            "get_farm_memory",
            "delete_farm_memory",
            "navigate_dashboard",
        )
    ):
        if rule_res.is_confirmation_response or rule_res.tool_name:
            return rule_res

    # 2. Primary Cloud LLM: Gemini Flash (when GEMINI_API_KEY is configured)
    if is_gemini_configured():
        valid_names = {t.name for t in registry.get_all_tools()}
        ctx_summary = {
            "last_crop": context.last_crop,
            "last_district": context.last_district,
            "active_language": context.active_language,
            "active_view": context.active_view,
            "saved_plots_count": len(context.saved_plots),
        }
        gemini_res = await extract_intent_with_gemini(
            text=text,
            context_summary=ctx_summary,
            tools_schema=registry.get_llm_tools_schema(),
            valid_tool_names=valid_names,
        )
        if gemini_res and gemini_res.get("tool_name"):
            tool_name = gemini_res["tool_name"]
            if registry.get_tool(tool_name):
                logger.info(f"Gemini recognized tool: {tool_name} with args: {gemini_res.get('arguments')}")
                return IntentExtractionResult(
                    intent=gemini_res.get("intent", tool_name),
                    tool_name=tool_name,
                    arguments=gemini_res.get("arguments", {}),
                    tool_calls=gemini_res.get("tool_calls", []),
                    provider=gemini_res.get("provider", f"Gemini ({get_gemini_model()})"),
                    raw_response=gemini_res.get("raw_response"),
                )

    # 3. Fallback Local LLM: Ollama if available
    is_available, _ = await check_ollama_status()
    if is_available:
        try:
            compact_tools = [
                {
                    "name": t.name,
                    "description": t.description[:100],
                    "params": [p.name for p in t.parameters],
                }
                for t in registry.get_all_tools()
            ]
            system_prompt = (
                "You are the NLU intent and parameter parser for Vivasayi AI in Tamil Nadu.\n"
                "Respond ONLY with JSON: {\"intent\": \"<tool>\", \"tool_name\": \"<tool_or_null>\", \"arguments\": {...}}.\n"
                f"Tools: {json.dumps(compact_tools)}\n"
                f"Context: last_crop={context.last_crop}, last_district={context.last_district}"
            )

            prompt = f"User utterance: '{text}'"

            async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
                resp = await client.post(
                    f"{OLLAMA_BASE_URL}/api/chat",
                    json={
                        "model": OLLAMA_MODEL,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                        "stream": False,
                        "think": False,
                        "format": "json",
                        "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 96},
                    },
                )

                if resp.status_code == 200:
                    result_json = resp.json()
                    content = result_json.get("message", {}).get("content", "").strip()
                    parsed = json.loads(content)
                    tool_name = parsed.get("tool_name") or parsed.get("intent")
                    if tool_name and registry.get_tool(tool_name):
                        logger.info(f"Ollama recognized tool: {tool_name} with args: {parsed.get('arguments')}")
                        return IntentExtractionResult(
                            intent=tool_name,
                            tool_name=tool_name,
                            arguments=parsed.get("arguments", {}),
                            provider=f"Ollama ({OLLAMA_MODEL})",
                            raw_response=content,
                        )
        except Exception as e:
            logger.warning(f"Ollama inference notice ({type(e).__name__}: {e}). Falling back to SemanticRuleExtractor.")

    # 4. Resilient Zero-Config Rule Fallback
    logger.info("Using SemanticRuleExtractor (Zero-Config Fallback)")
    return rule_res


def synthesize_spoken_response(
    tool_result: ToolExecutionResult,
    language: str = "ta",
) -> str:
    """
    Synthesize natural voice response in Tamil or English based strictly on validated tool results.
    The LLM never invents data; voice text is guaranteed to match the backend facts.
    """
    if language == "ta":
        return tool_result.spoken_text_ta or "உங்கள் கோரிக்கை நிறைவேற்றப்பட்டது."
    else:
        return tool_result.spoken_text_en or "Your request has been processed."


async def synthesize_grounded_spoken_response(
    tool_result: ToolExecutionResult,
    language: str = "ta",
    user_query: str = "",
) -> str:
    """
    Use Gemini Flash to refine spoken responses strictly from verified tool_data for
    informational categories (rag, advisory, weather, market), keeping financial readbacks,
    confirmations, and errors 100% deterministic. Falls back seamlessly if Gemini is absent or throttled.
    """
    base_text = synthesize_spoken_response(tool_result, language=language)
    eligible_category = tool_result.category in ("rag", "advisory", "weather", "market") or language == "hi"
    if (
        not is_gemini_configured()
        or not tool_result.success
        or tool_result.status != "success"
        or tool_result.pending_action
        or not eligible_category
        or not isinstance(tool_result.data, dict)
        or not tool_result.data
    ):
        return base_text

    enhanced = await synthesize_grounded_response_with_gemini(
        base_spoken_text=base_text,
        tool_name=tool_result.tool_name,
        tool_data=tool_result.data,
        language=language,
        user_query=user_query,
    )
    return enhanced or base_text
