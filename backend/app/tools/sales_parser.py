import re
from datetime import date
from typing import Dict, Any, Optional, Tuple
from .expense_parser import parse_transaction_date, extract_crop_from_text

TAMIL_NUMBER_WORDS: Dict[str, float] = {
    "ஒரு": 1, "ஒன்று": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
    "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7,
    "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10, "இருபது": 20, "முப்பது": 30,
    "நாற்பது": 40, "ஐம்பது": 50, "நூறு": 100,
}

HOUSEHOLD_KEYWORDS = [
    "வீட்டு செலவு", "வீட்டுக்கு", "மளிகை", "குடும்ப செலவு", "குடும்ப",
    "பள்ளி கட்டணம்", "மருத்துவம்", "மருத்துவ செலவு", "வீட்டு வாடகை",
    "household", "family", "grocery", "groceries", "home expense",
    "house rent", "school fee", "medical", "domestic",
]

UNIT_NORMALIZATION = {
    "மூட்டை": "bags", "bag": "bags", "bags": "bags",
    "கிலோ": "kg", "kg": "kg", "kilo": "kg",
    "குவிண்டால்": "quintals", "quintal": "quintals", "quintals": "quintals",
    "டன்": "tons", "ton": "tons", "tons": "tons",
    "தார்": "bunches", "bunch": "bunches", "bunches": "bunches",
    "பெட்டி": "crates", "crate": "crates", "crates": "crates",
}


def is_household_utterance(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in HOUSEHOLD_KEYWORDS)


def _clean_number(num_str: str) -> float:
    return float(num_str.replace(",", "").strip())


def extract_quantity(text: str) -> Tuple[Optional[float], str]:
    """Extract numeric quantity and normalized unit from spoken Tamil/English utterance."""
    m = re.search(
        r'(\d+(?:\.\d+)?)\s*(மூட்டை|bags?|கிலோ|kg|kilo|குவிண்டால்|quintals?|டன்|tons?|தார்|bunch(?:es)?|பெட்டி|crates?)',
        text,
        re.I,
    )
    if m:
        val = float(m.group(1))
        raw_u = m.group(2).lower()
        return val, UNIT_NORMALIZATION.get(raw_u, raw_u)

    for word, num in TAMIL_NUMBER_WORDS.items():
        m_word = re.search(
            rf'{word}\s+(மூட்டை|கிலோ|குவிண்டால்|டன்|தார்|பெட்டி)',
            text,
        )
        if m_word:
            return float(num), UNIT_NORMALIZATION.get(m_word.group(1), m_word.group(1))

    return None, "units"


def extract_unit_price(text: str) -> Optional[float]:
    """Extract per-unit price from Tamil or English pricing expressions."""
    # Tamil: ஒரு மூட்டை 1800 / மூட்டை ஒன்றுக்கு 1800 / கிலோ 30 ரூபாய் / ஒரு கிலோவுக்கு 35
    ta_patterns = [
        r'(?:ஒரு|ஒன்றுக்கு)\s*(?:மூட்டை|கிலோ|குவிண்டால்|டன்|தார்|பெட்டி)(?:வுக்கு|க்கு)?\s*(?:₹|rs\.?|ரூபாய்)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
        r'(?:மூட்டை|கிலோ|குவிண்டால்|டன்|தார்|பெட்டி)\s*(?:ஒன்றுக்கு|ஒன்னு|வீதம்)\s*(?:₹|rs\.?|ரூபாய்)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
    ]
    for pat in ta_patterns:
        m = re.search(pat, text, re.I)
        if m:
            return _clean_number(m.group(1))

    # English: at 30 per kg / @ 1800 / 30 per kg / 1800 each
    en_patterns = [
        r'(?:at|@)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:per\s*\w+|/\s*\w+|each)?',
        r'(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:per\s*(?:kg|bag|bags|quintal|ton|crate|bunch)|/\s*(?:kg|bag|qtl)|each)',
    ]
    for pat in en_patterns:
        m = re.search(pat, text, re.I)
        if m:
            return _clean_number(m.group(1))

    return None


def _clean_tamil_buyer(raw_name: str) -> str:
    """Normalize Tamil case suffixes while preserving final 'ன்' in names like முருகன்."""
    s = raw_name.strip()
    s = re.sub(r'(?:னிடமிருந்து|னிடம்|னுக்கு)$', 'ன்', s)
    s = re.sub(r'(?:ிடமிருந்து|ிடம்|உக்கு|வுக்கு|க்கு)$', '', s)
    return s or raw_name


def extract_buyer_name(text: str) -> Optional[str]:
    """Extract buyer / trader / mandi name from Tamil or English utterance."""
    # Tamil: வியாபாரி முருகன் / வியாபாரி முருகனுக்கு / முருகனிடமிருந்து
    m_trader = re.search(r'(?:வியாபாரி|வாங்குபவர்|கடைக்காரர்)\s+([^\s,0-9]+)', text)
    if m_trader:
        return _clean_tamil_buyer(m_trader.group(1))

    # English: "to Kovai Mandi", "to Murugan", "from Murugan", "buyer Raja"
    m_en = re.search(
        r'\b(?:to|from|buyer|trader|merchant)\b\s+([A-Za-z][A-Za-z0-9\s]{1,28}?)(?=\s+(?:at|for|on|today|yesterday|with|received|paid|balance|due|on credit|@|\d|,|$))',
        text,
        re.I,
    )
    if m_en:
        cand = m_en.group(1).strip()
        if cand.lower() not in ("credit", "full", "cash", "sale", "me", "the"):
            return cand.title()

    # Tamil dative/ablative fallback: "<Name>னிடம்" / "<Name>னிடமிருந்து"
    m_ta_abl = re.search(r'([^\s,0-9]{2,20}(?:னிடமிருந்து|னிடம்|ிடமிருந்து|ிடம்))', text)
    if m_ta_abl:
        cleaned = _clean_tamil_buyer(m_ta_abl.group(1))
        if cleaned not in ("யார்", "எந்த"):
            return cleaned

    return None


def parse_sale_utterance(
    text: str,
    session_crop: Optional[str] = None,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Parse crop, quantity, unit price, total, buyer, date, received payment, and outstanding balance
    from a natural Tamil, Tanglish, or English sale utterance.
    """
    t = text.lower()
    crop = extract_crop_from_text(text) or session_crop
    qty_val, qty_unit = extract_quantity(text)
    explicit_unit_price = extract_unit_price(text)
    unit_price = explicit_unit_price
    buyer = extract_buyer_name(text) or "General Buyer"
    sale_date = parse_transaction_date(text, reference_date=reference_date)

    # Extract explicit received payment amount
    received_amount: Optional[float] = None
    rec_patterns = [
        r'(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:ரூபாய்|rs\.?|₹)?\s*(?:பெற்றேன்|கிடைத்தது|வந்தது|தந்தார்|கொடுத்தார்|வாங்கினேன்)',
        r'(?:முன்பணம்|பெற்றது|advance|received|paid|collected|got)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
        r'(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:₹|rs\.?)?\s*(?:received|paid|advance|collected)',
    ]
    for pat in rec_patterns:
        m_rec = re.search(pat, text, re.I)
        if m_rec:
            received_amount = _clean_number(m_rec.group(1))
            break

    # Extract explicit balance / due amount
    explicit_balance: Optional[float] = None
    bal_patterns = [
        r'(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:ரூபாய்)?\s*(?:பாக்கி|நிலுவை)',
        r'(?:balance|due|pending)\s*(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
    ]
    for pat in bal_patterns:
        m_bal = re.search(pat, text, re.I)
        if m_bal:
            explicit_balance = _clean_number(m_bal.group(1))
            break

    # Extract explicit total amount if stated directly ("மொத்தம் 36000", "36000 ரூபாய்க்கு", "for 140000")
    explicit_total: Optional[float] = None
    tot_patterns = [
        r'(?:மொத்தம்|total)\s*(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
        r'(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:ரூபாய்க்கு|க்கு)',
        r'for\s+(?:₹|rs\.?)?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
    ]
    for pat in tot_patterns:
        m_tot = re.search(pat, text, re.I)
        if m_tot:
            val = _clean_number(m_tot.group(1))
            # Avoid picking up unit_price or received_amount as explicit_total
            if val != unit_price and val != received_amount:
                explicit_total = val
                break

    # Deterministic Total Calculation
    total_amount: Optional[float] = None
    if qty_val is not None and unit_price is not None:
        total_amount = round(qty_val * unit_price, 2)
    elif explicit_total is not None:
        total_amount = round(explicit_total, 2)
        if qty_val and qty_val > 0 and unit_price is None:
            unit_price = round(total_amount / qty_val, 2)
    elif unit_price is not None and qty_val is None:
        qty_val = 1.0
        total_amount = round(unit_price, 2)

    # Resolve received_amount vs outstanding_balance
    is_credit = any(k in t for k in ["கடன்", "பணம் வரவில்லை", "பணம் வரல", "on credit", "credit", "unpaid", "not paid"])
    is_full = any(k in t for k in ["முழு பணம்", "முழுவதும்", "full payment", "paid in full", "fully paid"])

    final_received: Optional[float] = None
    if total_amount is not None:
        if received_amount is not None:
            final_received = min(total_amount, round(received_amount, 2))
        elif explicit_balance is not None:
            final_received = max(0.0, round(total_amount - explicit_balance, 2))
        elif is_credit:
            final_received = 0.0
        elif is_full or True:
            final_received = total_amount

    outstanding_balance = round(max(0.0, total_amount - final_received), 2) if (total_amount is not None and final_received is not None) else None

    return {
        "crop": crop,
        "quantity_value": qty_val if qty_val is not None else 1.0,
        "quantity_unit": qty_unit,
        "unit_price": unit_price,
        "total_amount": total_amount,
        "received_amount": final_received,
        "outstanding_balance": outstanding_balance,
        "buyer": buyer,
        "sale_date": sale_date,
        "has_rich_details": bool(explicit_unit_price is not None or buyer != "General Buyer" or (outstanding_balance is not None and outstanding_balance > 0) or is_credit or received_amount is not None),
    }
