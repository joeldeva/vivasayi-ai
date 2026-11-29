import re
import logging
from typing import Dict, Any, Optional, Tuple
from .fts_indexer import search_advisories

logger = logging.getLogger("vivasayi.rag.service")

# Growth stage mappings across Tamil, English and Tanglish
GROWTH_STAGE_MAP = {
    "nursery": ["nursery", "seedling", "நாற்று", "நாற்றங்கால்", "விதை நேர்த்தி"],
    "vegetative": ["vegetative", "tillering", "வளர்ச்சி", "தூர்", "தூர் கட்டுதல்", "இலை பருவம்"],
    "flowering": ["flowering", "flower", "bloom", "பூ", "பூக்கும்", "பூக்கும் பருவம்", "பூ பிடிக்கும் பருவம்"],
    "fruiting": ["fruiting", "fruit", "pod", "boll", "milking", "grain_filling", "காய்", "காய் பிடிக்கும்", "பால் பிடிக்கும்", "கதிர்", "மணிகள்"],
    "harvesting": ["harvesting", "harvest", "mature", "அறுவடை", "முற்றிய"],
}


def normalize_growth_stage(text: str) -> Optional[str]:
    """Extract and normalize crop growth stage from utterance."""
    t = text.lower()
    for stage, keywords in GROWTH_STAGE_MAP.items():
        if any(k in t for k in keywords):
            return stage
    return None


def get_growth_stage_display(stage: str, language: str = "ta") -> str:
    """Return human readable label for growth stage."""
    displays = {
        "nursery": {"ta": "நாற்றுப்பருவம் (Nursery)", "en": "Nursery Stage"},
        "vegetative": {"ta": "வளர்ச்சி / தூர் கட்டும் பருவம் (Vegetative)", "en": "Vegetative / Tillering Stage"},
        "flowering": {"ta": "பூக்கும் பருவம் (Flowering)", "en": "Flowering Stage"},
        "fruiting": {"ta": "காய் / கதிர் பருவம் (Fruiting)", "en": "Fruiting / Grain Filling Stage"},
        "harvesting": {"ta": "அறுவடைப் பருவம் (Harvesting)", "en": "Harvesting Stage"},
    }
    info = displays.get(stage, {"ta": "வளர்ச்சிப் பருவம்", "en": "Growth Stage"})
    return info["ta"] if language == "ta" else info["en"]


async def get_source_grounded_advisory(
    query: str,
    crop: Optional[str] = None,
    location: Optional[str] = None,
    growth_stage: Optional[str] = None,
    language: str = "ta",
) -> Dict[str, Any]:
    """
    Retrieve grounded crop advisory from TNAU & Tamil Agri dataset.
    Requires crop, location and growth stage.
    Never invents unverified diagnoses or chemical dosages.
    """
    # Search SQLite FTS5 index
    evidence_list = search_advisories(
        query=query,
        crop=crop,
        growth_stage=growth_stage,
        district=location,
        limit=2,
    )

    if not evidence_list:
        # Strictly avoid inventing unsupported diagnoses or dangerous chemical dosages
        spoken_ta = (
            f"மன்னிக்கவும், {crop or 'உங்கள் பயிர்'} பயிரில் இந்த குறிப்பிட்ட அறிகுறிகளுக்கு "
            "சரிபார்க்கப்பட்ட அதிகாரப்பூர்வ தீர்வு TNAU வழிகாட்டி தரவுத்தளத்தில் கிடைக்கவில்லை. "
            "தவறான ரசாயனங்களை பயன்படுத்துவதை தவிர்க்கவும். "
            "உங்கள் பகுதி வேளாண்மை உதவி அலுவலர் அல்லது அருகிலுள்ள வேளாண் அறிவியல் மையத்தை (KVK) அணுகவும்."
        )
        spoken_en = (
            f"Sorry, no verified agronomic diagnosis for these symptoms on {crop or 'your crop'} "
            "was found in our grounded TNAU database. To avoid crop damage, please consult your local "
            "Agricultural Extension Officer or nearest Krishi Vigyan Kendra (KVK)."
        )

        return {
            "card_title": f"ஆலோசனை கிடைக்கவில்லை (No Grounded Match: {crop or 'Crop'})",
            "card_badge": "UNVERIFIED SYMPTOM",
            "card_data": {
                "crop": crop or "Not specified",
                "location": location or "Not specified",
                "growth_stage": growth_stage or "Not specified",
                "query": query,
                "message_ta": "இந்த அறிகுறிக்கு சரிபார்க்கப்பட்ட தீர்வு TNAU தரவுத்தளத்தில் இல்லை. தவறான பூச்சிக்கொல்லி பயன்பாட்டை தவிர்க்கவும்.",
                "message_en": "No verified solution found in TNAU records. Consult local extension authorities.",
                "helpline": "Kisan Call Centre: 1800-180-1551 (Toll Free)",
            },
            "spoken_text_ta": spoken_ta,
            "spoken_text_en": spoken_en,
            "grounded": False,
        }

    # Best grounded match retrieved from official institutional corpus
    best = evidence_list[0]
    cond_ta = best["condition_name_ta"]
    cond_en = best["condition_name"]
    crop_display = best["crop_ta"] if language == "ta" else best["crop"]
    stage_display = get_growth_stage_display(growth_stage or "vegetative", language)

    spoken_ta = (
        f"{location} பகுதியில் {stage_display}ில் உள்ள {crop_display} பயிரில் "
        f"அறிகுறிகள் '{cond_ta}' நோயை/பூச்சியை குறிக்கிறது. "
        f"உடனடி இயற்கை தீர்வு: {best['organic_remedy_ta']} "
        f"தேவைப்பட்டால் பரிந்துரைக்கப்பட்ட ரசாயனம்: {best['chemical_remedy_ta']} "
        f"தகவல் ஆதாரம்: TNAU அக்ரிடெக் போர்டல்."
    )

    spoken_en = (
        f"In {location}, for {crop_display} at {stage_display}, symptoms match '{cond_en}'. "
        f"Recommended Bio-control: {best['organic_remedy_en']} "
        f"Approved Chemical Treatment: {best['chemical_remedy_en']} "
        f"Source: TNAU Agritech Portal."
    )

    return {
        "card_title": f"பயிர் பாதுகாப்பு அறிக்கை ({cond_en})",
        "card_badge": "TNAU GROUNDED RAG",
        "card_data": {
            "condition_name": cond_en,
            "condition_name_ta": cond_ta,
            "crop": best["crop"],
            "crop_ta": best["crop_ta"],
            "location": location or "Tamil Nadu",
            "growth_stage": stage_display,
            "symptoms_ta": best["symptoms_ta"],
            "symptoms_en": best["symptoms_en"],
            "organic_remedy_ta": best["organic_remedy_ta"],
            "organic_remedy_en": best["organic_remedy_en"],
            "chemical_remedy_ta": best["chemical_remedy_ta"],
            "chemical_remedy_en": best["chemical_remedy_en"],
            "cultural_practices_ta": best["cultural_practices_ta"],
            "cultural_practices_en": best["cultural_practices_en"],
            "sources": [
                {
                    "title": best["source_title"],
                    "url": best["source_url"],
                    "attribution": best["attribution"],
                }
            ],
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
        "grounded": True,
    }
