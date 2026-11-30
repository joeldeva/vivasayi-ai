import sqlite3
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
from ..db import DB_PATH
from .corpus import AGRICULTURAL_ADVISORY_CORPUS

logger = logging.getLogger("vivasayi.rag.fts")


def init_fts_index():
    """Initialize SQLite FTS5 table and populate agricultural knowledge base if empty."""
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()

            # Create FTS5 virtual table for full-text search with BM25 ranking
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS crop_advisory_fts USING fts5(
                    id UNINDEXED,
                    crop,
                    crop_ta,
                    condition_name,
                    condition_name_ta,
                    growth_stages,
                    growth_stages_ta,
                    target_districts,
                    symptoms_ta,
                    symptoms_en,
                    organic_remedy_ta,
                    organic_remedy_en,
                    chemical_remedy_ta,
                    chemical_remedy_en,
                    cultural_practices_ta,
                    cultural_practices_en,
                    source_title UNINDEXED,
                    source_url UNINDEXED,
                    attribution UNINDEXED,
                    tokenize='unicode61'
                )
            """)

            # Check if index already has data
            cursor.execute("SELECT COUNT(*) FROM crop_advisory_fts")
            count = cursor.fetchone()[0]

            if count < len(AGRICULTURAL_ADVISORY_CORPUS):
                logger.info(f"Populating crop_advisory_fts with {len(AGRICULTURAL_ADVISORY_CORPUS)} verified advisories...")
                cursor.execute("DELETE FROM crop_advisory_fts")
                for item in AGRICULTURAL_ADVISORY_CORPUS:
                    cursor.execute("""
                        INSERT INTO crop_advisory_fts (
                            id, crop, crop_ta, condition_name, condition_name_ta,
                            growth_stages, growth_stages_ta, target_districts,
                            symptoms_ta, symptoms_en, organic_remedy_ta, organic_remedy_en,
                            chemical_remedy_ta, chemical_remedy_en, cultural_practices_ta,
                            cultural_practices_en, source_title, source_url, attribution
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        item["id"],
                        item["crop"],
                        item["crop_ta"],
                        item["condition_name"],
                        item["condition_name_ta"],
                        " ".join(item.get("growth_stages", [])),
                        " ".join(item.get("growth_stages_ta", [])),
                        " ".join(item.get("target_districts", [])),
                        item["symptoms_ta"],
                        item["symptoms_en"],
                        item["organic_remedy_ta"],
                        item["organic_remedy_en"],
                        item["chemical_remedy_ta"],
                        item["chemical_remedy_en"],
                        item["cultural_practices_ta"],
                        item["cultural_practices_en"],
                        item["source_title"],
                        item["source_url"],
                        item["attribution"],
                    ))
                conn.commit()
                logger.info(f"crop_advisory_fts successfully populated ({len(AGRICULTURAL_ADVISORY_CORPUS)} records).")
    except Exception as e:
        logger.error(f"Failed to initialize crop_advisory_fts index: {e}", exc_info=True)


STOP_WORDS = {
    "மற்றும்", "ஒரு", "என்", "என்ன", "எப்படி", "எங்கு", "உள்ள", "இருக்கும்",
    "வந்து", "போகுது", "வருது", "நிற", "செய்வது", "பண்ணுவது", "தெளிக்கணும்",
    "தெளிப்பது", "தெளிக்கலாம்", "பார்க்கலாம்", "மருந்து", "செடி", "பயிர்",
    "நோய்", "பூச்சி", "பருவம்", "அறுவடை", "அறுவடைப்", "மதுரை", "தஞ்சாவூர்",
    "நெல்", "வாழை", "தக்காளி", "வெங்காயம்", "மஞ்சள்", "கரும்பு", "பருத்தி", "நிலக்கடலை",
    "and", "the", "in", "is", "of", "to", "my", "our", "have", "has", "what",
    "how", "why", "medicine", "spray", "plant", "crop", "crop's", "leaves",
    "disease", "pest", "stage", "symptom", "symptoms", "harvesting", "vegetative", "flowering",
    "paddy", "rice", "banana", "tomato", "onion", "turmeric", "sugarcane", "cotton", "groundnut",
    "thanjavur", "madurai", "salem", "coimbatore",
}

PUNCTUATION_CHARS = set('"\'*^:?,!();{}/+\\-~`[]@#$%&=<>|.')


def _sanitize_fts_query(text: str) -> str:
    """Clean query string for SQLite FTS5 MATCH syntax and filter out conversational stop words."""
    cleaned = "".join(" " if c in PUNCTUATION_CHARS else c for c in text)
    words = [
        w.strip() for w in cleaned.split()
        if len(w.strip()) > 1 and w.lower() not in STOP_WORDS
    ]
    if not words:
        return ""
    # Search each content word quoted as a literal to avoid FTS syntax errors
    tokens = " OR ".join(f'"{w}"' for w in words)
    return f"({tokens})"


def search_advisories(
    query: str,
    crop: Optional[str] = None,
    growth_stage: Optional[str] = None,
    district: Optional[str] = None,
    limit: int = 2,
) -> List[Dict[str, Any]]:
    """
    Execute source-grounded search against SQLite FTS5 index.
    Filters by crop and growth stage.
    Never returns unverified diagnoses or unrelated diseases.
    """
    results: List[Dict[str, Any]] = []
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            fts_match_parts = []
            has_symptom_query = False
            if query and query.strip():
                sanitized = _sanitize_fts_query(query)
                if sanitized:
                    fts_match_parts.append(sanitized)
                    has_symptom_query = True
                else:
                    # Query contained only stop words or unsupported phrases -> cannot diagnose
                    return []

            if crop:
                fts_match_parts.append(f'(crop : "{crop}" OR crop_ta : "{crop}")')

            if growth_stage:
                fts_match_parts.append(f'(growth_stages : "{growth_stage}" OR growth_stages_ta : "{growth_stage}")')

            match_clause = " AND ".join(fts_match_parts) if fts_match_parts else "*"

            like_param = f"%{query.strip()}%" if query else "%"

            sql = """
                SELECT 
                    id, crop, crop_ta, condition_name, condition_name_ta,
                    growth_stages, growth_stages_ta, target_districts,
                    symptoms_ta, symptoms_en, organic_remedy_ta, organic_remedy_en,
                    chemical_remedy_ta, chemical_remedy_en, cultural_practices_ta,
                    cultural_practices_en, source_title, source_url, attribution,
                    bm25(crop_advisory_fts, 5.0, 5.0, 100.0, 100.0, 2.0, 2.0, 1.0, 25.0, 25.0, 2.0, 2.0, 2.0, 2.0, 1.0, 1.0) as rank
                FROM crop_advisory_fts
                WHERE crop_advisory_fts MATCH ?
                ORDER BY (CASE WHEN condition_name_ta LIKE ? OR condition_name LIKE ? THEN 0 ELSE 1 END), rank ASC
                LIMIT ?
            """

            cursor.execute(sql, (match_clause, like_param, like_param, limit))
            rows = cursor.fetchall()

            # If no match with strict growth_stage, retry keeping crop & symptom query
            if not rows and growth_stage and has_symptom_query and crop:
                sanitized = _sanitize_fts_query(query)
                if sanitized:
                    relaxed_clause = f'(crop : "{crop}" OR crop_ta : "{crop}") AND {sanitized}'
                    cursor.execute(sql, (relaxed_clause, like_param, like_param, limit))
                    rows = cursor.fetchall()

            for row in rows:
                results.append(dict(row))

    except Exception as e:
        logger.warning(f"Error during FTS5 search: {e}", exc_info=True)

    return results
