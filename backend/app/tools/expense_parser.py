import re
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional, List, Tuple

# Ordered longest-match-first item & category mapping (Tamil, Tanglish, English)
ITEM_CATEGORY_RULES: List[Tuple[List[str], str, str]] = [
    (["களை எடுப்பு கூலி", "களை எடுப்பு", "களையெடுத்தல்", "களை கூலி", "weeding labor", "weeding"], "களை எடுப்பு கூலி (Weeding Labor)", "labor"),
    (["நடவு கூலி", "நடவு", "transplanting", "planting labor"], "நடவு கூலி (Planting Labor)", "labor"),
    (["அறுவடை கூலி", "harvesting labor", "harvest labor"], "அறுவடை கூலி (Harvesting Labor)", "labor"),
    (["ஆள் கூலி", "வேலை ஆள்", "கூலி செலவு", "கூலி", "coolie", "cooli", "kooli", "farm labor", "labour", "labor", "wages"], "ஆள் கூலி (Farm Labor)", "labor"),

    (["தொழு உரம்", "மண்புழு உரம்", "vermicompost", "compost", "manure"], "இயற்கை உரம் (Compost)", "fertilizer"),
    (["காம்ப்ளக்ஸ்", "complex", "npk"], "காம்ப்ளக்ஸ் உரம் (NPK)", "fertilizer"),
    (["யூரியா", "urea"], "யூரியா (Urea)", "fertilizer"),
    (["டிஏபி", "dap"], "டிஏபி (DAP)", "fertilizer"),
    (["பொட்டாஷ்", "potash", "mop"], "பொட்டாஷ் (MOP)", "fertilizer"),
    (["உரம்", "உர செலவு", "உரச்செலவு", "உரப்", "fertilizer", "fertiliser"], "உரம் (Fertilizer)", "fertilizer"),

    (["களைக்கொல்லி", "weedicide", "herbicide"], "களைக்கொல்லி (Herbicide)", "pesticide"),
    (["பூஞ்சாண", "fungicide"], "பூஞ்சாண மருந்து (Fungicide)", "pesticide"),
    (["வேப்ப எண்ணெய்", "neem oil", "neem"], "வேப்ப எண்ணெய் (Neem Oil)", "pesticide"),
    (["பூச்சிக்கொல்லி", "பூச்சி மருந்து", "மருந்து", "pesticide", "insecticide", "spray"], "பூச்சி மருந்து (Pesticide)", "pesticide"),

    (["நாற்று", "seedlings", "nursery"], "நாற்று (Seedlings)", "seeds"),
    (["விதைகள்", "விதை", "seeds", "seed"], "விதை (Seeds)", "seeds"),

    (["டீசல்", "diesel"], "டீசல் (Diesel)", "machinery_fuel"),
    (["பெட்ரோல்", "petrol", "fuel"], "பெட்ரோல் (Fuel)", "machinery_fuel"),
    (["டிராக்டர்", "ரோட்டவேட்டர்", "உழவு", "tractor", "rotavator", "plowing", "ploughing", "harvester"], "டிராக்டர் / உழவு (Tractor)", "machinery_fuel"),

    (["வண்டி வாடகை", "சரக்கு வாடகை", "லாரி", "transport", "freight", "lorry", "auto"], "வண்டி வாடகை (Transport)", "transport"),
    (["சொட்டு நீர்", "மின்சாரம்", "மோட்டார்", "பைப்", "drip", "irrigation", "electricity", "pump", "motor", "pipe"], "பாசன செலவு (Irrigation)", "irrigation"),
]

CATEGORY_LABELS_TA: Dict[str, str] = {
    "fertilizer": "உரம்",
    "seeds": "விதை/நாற்று",
    "pesticide": "பூச்சி மருந்து",
    "labor": "ஆள் கூலி",
    "machinery_fuel": "எரிபொருள்/டிராக்டர்",
    "transport": "போக்குவரத்து",
    "irrigation": "பாசனம்",
    "general": "பொது செலவு",
}

CROP_KEYWORDS: List[Tuple[List[str], str]] = [
    (["நெல்", "அரிசி", "paddy", "rice", "nel", "nellu", "nello", "nella", "arisi"], "paddy"),
    (["தக்காளி", "tomato", "thakkali", "takkali"], "tomato"),
    (["வெங்காயம்", "சின்ன வெங்காயம்", "onion", "shallot", "vengayam"], "onion"),
    (["மஞ்சள்", "turmeric", "manjal"], "turmeric"),
    (["கரும்பு", "sugarcane", "karumbu"], "sugarcane"),
    (["பருத்தி", "cotton", "paruthi"], "cotton"),
    (["வாழை", "banana", "vazhai", "valai"], "banana"),
    (["நிலக்கடலை", "வேர்க்கடலை", "groundnut", "peanut"], "groundnut"),
    (["மக்காச்சோளம்", "maize", "corn"], "maize"),
    (["கத்திரிக்காய்", "brinjal", "eggplant"], "brinjal"),
]


def parse_transaction_date(text: str, reference_date: Optional[date] = None) -> str:
    """Resolve spoken relative or explicit date expressions to YYYY-MM-DD."""
    ref = reference_date or datetime.now().date()
    t = text.lower()

    if any(k in t for k in ["முந்தாநேற்று", "முந்தா நேத்து", "day before yesterday"]):
        return (ref - timedelta(days=2)).strftime("%Y-%m-%d")
    if any(k in t for k in ["நேற்று", "நேத்து", "yesterday"]):
        return (ref - timedelta(days=1)).strftime("%Y-%m-%d")
    if any(k in t for k in ["இன்று", "இன்னைக்கு", "இன்றைய", "today"]):
        return ref.strftime("%Y-%m-%d")

    m_days = re.search(r'(\d+)\s*(?:நாட்களுக்கு முன்|நாள் முன்|days?\s*ago)', t)
    if m_days:
        try:
            d_ago = int(m_days.group(1))
            return (ref - timedelta(days=d_ago)).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # Explicit ISO YYYY-MM-DD
    m_iso = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', text)
    if m_iso:
        try:
            y, mo, dy = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
            return date(y, mo, dy).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # Explicit DD/MM/YYYY or DD-MM-YYYY
    m_dmy = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', text)
    if m_dmy:
        try:
            dy, mo, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
            return date(y, mo, dy).strftime("%Y-%m-%d")
        except ValueError:
            pass

    return ref.strftime("%Y-%m-%d")


def extract_crop_from_text(text: str) -> Optional[str]:
    t = text.lower()
    for keywords, canonical in CROP_KEYWORDS:
        for k in keywords:
            if k.isascii():
                if re.search(rf'\b{re.escape(k)}\b', t):
                    return canonical
            elif k in t:
                return canonical
    return None


def _match_item_and_category(clause: str) -> Tuple[Optional[str], Optional[str]]:
    c_lower = clause.lower()
    for keywords, label, cat in ITEM_CATEGORY_RULES:
        if any(k.lower() in c_lower for k in keywords):
            return label, cat
    return None, None


def _strip_non_amount_numbers(text: str) -> str:
    """Remove date strings and acreage expressions before scanning for Rupee amounts."""
    cleaned = re.sub(r'\d{4}-\d{1,2}-\d{1,2}', ' ', text)
    cleaned = re.sub(r'\d{1,2}[/-]\d{1,2}[/-]\d{4}', ' ', cleaned)
    cleaned = re.sub(r'\d+(?:\.\d+)?\s*(?:acre|acres|ஏக்கர்|ஏக்|நாள்|நாட்களுக்கு|days?\s*ago)', ' ', cleaned, flags=re.I)
    return cleaned


def _extract_clause_amount(clause: str) -> Optional[float]:
    cleaned = _strip_non_amount_numbers(clause)
    m = re.search(
        r'(?:₹|rs\.?|inr|ரூபாய்|ரூ\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:₹|rs\.?|inr|ரூபாய்|ரூ\.?|ஆயிரம்|லட்சம்)?',
        cleaned,
        re.I,
    )
    if m:
        try:
            val = float(m.group(1).replace(",", ""))
            if "ஆயிரம்" in cleaned and val < 1000:
                val *= 1000
            if "லட்சம்" in cleaned:
                val *= 100000
            if val > 0:
                return val
        except ValueError:
            pass
    return None


def _split_into_expense_clauses(text: str) -> List[str]:
    """Split a multi-expense utterance by conjunctions, punctuation, and currency boundaries."""
    # Normalize conjunctions to pipe separator (use whitespace boundaries for Tamil words)
    normalized = re.sub(
        r'(?:\s*(?:,|;|&)\s*|\s+(?:மற்றும்|அப்புறம்|கூடவே|and)\s+)',
        '|',
        text,
        flags=re.I,
    )
    # Also split right after 'ரூபாய்'/'rs'/'₹' followed by words if two amounts appear in one segment
    segments = [s.strip() for s in normalized.split('|') if s.strip()]

    final_clauses: List[str] = []
    amount_token_re = re.compile(r'(\d+(?:,\d+)*(?:\.\d+)?\s*(?:ரூபாய்|ரூ\.?|rs\.?|inr|₹)?)', re.I)

    for seg in segments:
        cleaned_seg = _strip_non_amount_numbers(seg)
        matches = list(amount_token_re.finditer(cleaned_seg))
        if len(matches) <= 1:
            final_clauses.append(seg)
        else:
            # Multiple amounts in one unpunctuated segment (e.g. "urea 1200 dap 2400")
            # Split cleanly right after each matched amount end on the original segment
            orig_matches = list(amount_token_re.finditer(seg))
            # Filter out matches that look like dates or acres
            valid_ends = []
            for om in orig_matches:
                snippet = seg[max(0, om.start() - 2):min(len(seg), om.end() + 12)]
                if re.search(r'[/-]\d{2,4}|\b(?:acre|acres|ஏக்கர்|days?)\b', snippet, re.I):
                    continue
                valid_ends.append(om.end())

            if len(valid_ends) <= 1:
                final_clauses.append(seg)
            else:
                start_idx = 0
                for end_idx in valid_ends:
                    part = seg[start_idx:end_idx].strip()
                    if part:
                        final_clauses.append(part)
                    start_idx = end_idx
                tail = seg[start_idx:].strip()
                if tail:
                    final_clauses.append(tail)

    return final_clauses


def extract_multiple_expenses(
    text: str,
    session_crop: Optional[str] = None,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Extract one or more structured expenses from a natural Tamil, Tanglish, or English utterance.
    Captures item, amount, category, crop, and transaction_date, and flags any ambiguous clauses.
    """
    default_date = parse_transaction_date(text, reference_date=reference_date)
    sentence_crop = extract_crop_from_text(text) or session_crop

    clauses = _split_into_expense_clauses(text)
    entries: List[Dict[str, Any]] = []
    ambiguous: List[Dict[str, Any]] = []

    for clause in clauses:
        amt = _extract_clause_amount(clause)
        item_label, cat = _match_item_and_category(clause)
        clause_crop = extract_crop_from_text(clause) or sentence_crop
        clause_date = parse_transaction_date(clause, reference_date=reference_date) if any(
            k in clause.lower() for k in ["நேற்று", "நேத்து", "இன்று", "முந்தாநேற்று", "yesterday", "today"]
        ) or re.search(r'\d{1,4}[/-]\d{1,2}[/-]\d{2,4}', clause) else default_date

        if amt is not None and item_label and cat:
            entries.append({
                "tx_type": "expense",
                "item": item_label,
                "amount": round(float(amt), 2),
                "category": cat,
                "crop": clause_crop,
                "transaction_date": clause_date,
                "raw_clause": clause,
            })
        elif amt is None and item_label and cat:
            # Named item/category without an amount -> clarify missing amount
            ambiguous.append({
                "missing": "amount",
                "item": item_label,
                "category": cat,
                "crop": clause_crop,
                "transaction_date": clause_date,
                "raw_clause": clause,
            })
        elif amt is not None and (not item_label or not cat):
            # Amount present without an identifiable item/category -> clarify what it was spent on
            ambiguous.append({
                "missing": "item_or_category",
                "amount": round(float(amt), 2),
                "crop": clause_crop,
                "transaction_date": clause_date,
                "raw_clause": clause,
            })

    return {
        "entries": entries,
        "ambiguous": ambiguous,
        "default_crop": sentence_crop,
        "default_date": default_date,
    }
