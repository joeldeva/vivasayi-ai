import sys
import os
import asyncio
import unittest

sys.path.insert(0, os.path.abspath("backend"))

from app import db
from app.rag.fts_indexer import init_fts_index, search_advisories
from app.rag.advisory_service import get_source_grounded_advisory, normalize_growth_stage
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor


class TestSourceGroundedCropAdvisoryRAG(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()
        init_fts_index()

    def test_01_fts5_indexing_and_bm25_search(self):
        """FTS5 index returns relevant evidence with BM25 ranking."""
        results = search_advisories(query="குலை நோய்", crop="paddy", growth_stage="flowering")
        self.assertGreater(len(results), 0, "FTS5 should return at least one grounded advisory")
        top_match = results[0]
        self.assertEqual(top_match["crop"], "paddy")
        self.assertIn("blast", top_match["id"].lower())
        self.assertIn("Tricyclazole", top_match["chemical_remedy_en"])
        self.assertIn("TNAU", top_match["source_title"])

    def test_02_growth_stage_normalization(self):
        """Tamil and English growth stages are correctly recognized."""
        self.assertEqual(normalize_growth_stage("நாற்றுப்பருவம்"), "nursery")
        self.assertEqual(normalize_growth_stage("தூர் கட்டுதல் பருவம்"), "vegetative")
        self.assertEqual(normalize_growth_stage("பூக்கும் பருவம்"), "flowering")
        self.assertEqual(normalize_growth_stage("காய் பிடிக்கும் பருவம்"), "fruiting")
        self.assertEqual(normalize_growth_stage("harvesting stage"), "harvesting")

    def test_03_voice_slot_filling_multi_turn(self):
        """Multi-turn voice slot filling asks for crop, location, and growth stage."""
        async def run_test():
            ctx = SessionContext()
            # Turn 1: Farmer mentions symptom without crop, location, or stage
            utterance_1 = "இலைகளில் படகு வடிவ புள்ளிகள் தோன்றி காய்ந்து போகுது, என்ன மருந்து தெளிக்கணும்?"
            nlu_1 = SemanticRuleExtractor.parse(utterance_1, ctx)
            self.assertEqual(nlu_1.tool_name, "get_crop_advisory")

            # Execute tool: crop is missing -> needs clarification for crop
            step1 = await registry.execute(nlu_1.tool_name, nlu_1.arguments, False, "ta")
            self.assertEqual(step1.status, "needs_clarification")
            self.assertEqual(step1.ui_card["data"]["missing_parameter"], "crop")
            self.assertTrue("பயி" in step1.spoken_text_ta or "பயிரைப்" in step1.spoken_text_ta)
            ctx.pending_advisory_slot = "crop"

            # Turn 2: Farmer speaks the crop: "நெல்"
            nlu_2 = SemanticRuleExtractor.parse("நெல் பயிர்", ctx)
            self.assertEqual(ctx.last_crop, "paddy")
            self.assertIsNone(ctx.pending_advisory_slot)

            # Execute tool: location is missing -> needs clarification for location
            step2 = await registry.execute(nlu_2.tool_name, nlu_2.arguments, False, "ta")
            self.assertEqual(step2.status, "needs_clarification")
            self.assertEqual(step2.ui_card["data"]["missing_parameter"], "location")
            self.assertIn("மாவட்டம்", step2.spoken_text_ta)
            ctx.pending_advisory_slot = "location"

            # Turn 3: Farmer speaks location: "தஞ்சாவூர்"
            nlu_3 = SemanticRuleExtractor.parse("தஞ்சாவூர்", ctx)
            self.assertEqual(ctx.last_district, "Thanjavur")

            # Execute tool: growth stage is missing -> needs clarification for growth stage
            step3 = await registry.execute(nlu_3.tool_name, nlu_3.arguments, False, "ta")
            self.assertEqual(step3.status, "needs_clarification")
            self.assertEqual(step3.ui_card["data"]["missing_parameter"], "growth_stage")
            self.assertIn("பருவத்தில்", step3.spoken_text_ta)
            ctx.pending_advisory_slot = "growth_stage"

            # Turn 4: Farmer speaks growth stage: "பூக்கும் பருவம்"
            nlu_4 = SemanticRuleExtractor.parse("பூக்கும் பருவம்", ctx)
            self.assertEqual(ctx.last_growth_stage, "flowering")

            # Turn 4 execution: All 3 slots available -> Grounded RAG advisory executed!
            step4 = await registry.execute(nlu_4.tool_name, nlu_4.arguments, False, "ta")
            self.assertEqual(step4.status, "success")
            self.assertEqual(step4.ui_card["type"], "crop_advisory_rag")
            card_data = step4.ui_card["data"]
            self.assertEqual(card_data["crop"], "paddy")
            self.assertIn("Thanjavur", card_data["location"])
            self.assertIn("குலை நோய்", card_data["condition_name_ta"])
            self.assertIn("சூடோமோனாஸ்", card_data["organic_remedy_ta"])
            self.assertIn("டிரைசைக்ளோசோல்", card_data["chemical_remedy_ta"])
            self.assertGreater(len(card_data["sources"]), 0)
            self.assertIn("agritech.tnau.ac.in", card_data["sources"][0]["url"])

        asyncio.run(run_test())

    def test_04_no_hallucination_on_unknown_symptoms(self):
        """Never invent diagnoses or chemical dosages for unsupported symptoms."""
        async def run_test():
            res = await get_source_grounded_advisory(
                query="விசித்திரமான நீல நிற பூக்கள் மற்றும் ஊதா வைரஸ்",
                crop="banana",
                location="Madurai",
                growth_stage="harvesting",
                language="ta",
            )
            # If not in grounded corpus, must clearly indicate no grounded match and not hallucinate chemicals
            self.assertFalse(res["grounded"])
            self.assertIn("அதிகாரப்பூர்வ தீர்வு TNAU வழிகாட்டி தரவுத்தளத்தில் கிடைக்கவில்லை", res["spoken_text_ta"])
            self.assertIn("வேளாண் அறிவியல் மைய", res["spoken_text_ta"])
            self.assertIn("1800-180-1551", res["card_data"]["helpline"])

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
