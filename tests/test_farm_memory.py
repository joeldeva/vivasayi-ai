import sys
import os
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("backend"))

from app import db
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor, extract_intent_with_llm


class TestPersistentFarmMemory(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db_path = Path(self.tmpdir.name) / "test_farm_memory.db"
        self.db_patch = patch.object(db, "DB_PATH", self.test_db_path)
        self.db_patch.start()
        db.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.tmpdir.cleanup()

    def test_01_never_invent_missing_profile_info(self):
        """Empty database returns None for unset profile fields and never invents defaults."""
        async def run_test():
            ctx = SessionContext()
            nlu = SemanticRuleExtractor.parse("என் பண்ணை விவரம் காட்டு", ctx)
            self.assertEqual(nlu.tool_name, "get_farm_memory")

            res = await registry.execute(nlu.tool_name, nlu.arguments, language="ta")
            self.assertEqual(res.status, "success")
            self.assertEqual(res.ui_card["badge"], "NO PROFILE SET")
            prof = res.data["profile"]
            self.assertFalse(prof["is_configured"])
            self.assertIsNone(prof["farmer_name"])
            self.assertIsNone(prof["location_name"])
            self.assertIsNone(prof["district"])
            self.assertIsNone(prof["seasonal_budget"])
            self.assertEqual(res.data["plots"], [])

        asyncio.run(run_test())

    def test_02_voice_collection_auto_context_retrieval_across_sessions(self):
        """Collect profile, preferences, plots & budgets via voice, then retrieve automatically in a fresh session."""
        async def run_test():
            ctx = SessionContext()

            # 1. Save name, location, and preferences in Tamil
            u1 = "என் பெயர் கார்த்திக், ஊர் கும்பகோணம், எனக்கு இயற்கை விவசாயம் மற்றும் சொட்டு நீர் பிடிக்கும்"
            nlu1 = await extract_intent_with_llm(u1, ctx)
            self.assertEqual(nlu1.tool_name, "update_farm_memory")
            r1 = await registry.execute(nlu1.tool_name, nlu1.arguments, language="ta")
            self.assertEqual(r1.status, "success")
            self.assertEqual(r1.data["profile"]["farmer_name"], "கார்த்திக்")
            self.assertEqual(r1.data["profile"]["location_name"], "Kumbakonam")
            self.assertEqual(r1.data["profile"]["district"], "Thanjavur")
            self.assertEqual(r1.data["profile"]["preferences"]["farming_style"], "organic")
            self.assertEqual(r1.data["profile"]["preferences"]["irrigation_type"], "drip")

            # 2. Save plot with crop, acreage, sowing date, and plot budget
            u2 = "My East Field is 3 acres of paddy planted on June 15 with budget 25000"
            nlu2 = await extract_intent_with_llm(u2, ctx)
            self.assertEqual(nlu2.tool_name, "update_farm_memory")
            r2 = await registry.execute(nlu2.tool_name, nlu2.arguments, language="en")
            self.assertEqual(len(r2.data["plots"]), 1)
            plot = r2.data["plots"][0]
            self.assertEqual(plot["plot_name"], "East Field")
            self.assertEqual(plot["crop"], "paddy")
            self.assertEqual(plot["acreage"], 3.0)
            self.assertTrue(plot["sowing_date"].endswith("-06-15"))
            self.assertEqual(plot["budget"], 25000.0)

            # 3. Save seasonal budget
            u3 = "பண்ணை பட்ஜெட் 60000 ரூபாய்"
            nlu3 = SemanticRuleExtractor.parse(u3, ctx)
            r3 = await registry.execute(nlu3.tool_name, nlu3.arguments, language="ta")
            self.assertEqual(r3.data["profile"]["seasonal_budget"], 60000.0)

            # 4. Simulate new session / container restart -> hydrate fresh SessionContext from SQLite!
            ctx_new = SessionContext()
            ctx_new.hydrate_from_farm_memory()
            self.assertEqual(ctx_new.last_district, "Kumbakonam")
            self.assertEqual(ctx_new.last_crop, "paddy")
            self.assertEqual(ctx_new.get_saved_acreage("paddy"), 3.0)

            # Automatic context retrieval in weather & fertilizer queries without repeating location or acreage
            nlu_w = SemanticRuleExtractor.parse("இன்று மழை வருமா?", ctx_new)
            self.assertEqual(nlu_w.tool_name, "get_weather")
            self.assertEqual(nlu_w.arguments.get("location"), "Kumbakonam")

            nlu_f = SemanticRuleExtractor.parse("நெல்லுக்கு எவ்வளவு உரம் போடணும்?", ctx_new)
            self.assertEqual(nlu_f.tool_name, "calculate_fertilizer")
            self.assertEqual(nlu_f.arguments.get("crop"), "paddy")
            self.assertEqual(nlu_f.arguments.get("acreage"), 3.0)

        asyncio.run(run_test())

    def test_03_spoken_correction_and_deletion(self):
        """Support spoken corrections to plots/location and selective or full deletions."""
        async def run_test():
            ctx = SessionContext()

            # Seed profile & plot
            await registry.execute(
                "update_farm_memory",
                {
                    "farmer_name": "Karthik",
                    "location_name": "Kumbakonam",
                    "district": "Thanjavur",
                    "seasonal_budget": 50000.0,
                    "plot_name": "East Field",
                    "crop": "paddy",
                    "acreage": 3.0,
                },
                language="en",
            )

            # 1. Spoken plot acreage correction
            nlu_corr_plot = SemanticRuleExtractor.parse("Update East Field acreage to 4 acres", ctx)
            self.assertEqual(nlu_corr_plot.tool_name, "update_farm_memory")
            r_corr = await registry.execute(nlu_corr_plot.tool_name, nlu_corr_plot.arguments, language="en")
            self.assertEqual(r_corr.data["plots"][0]["acreage"], 4.0)

            # 2. Spoken location correction in Tamil and English
            nlu_corr_loc = SemanticRuleExtractor.parse("என் ஊரை மதுரை என்று மாற்று", ctx)
            self.assertEqual(nlu_corr_loc.tool_name, "update_farm_memory")
            r_loc = await registry.execute(nlu_corr_loc.tool_name, nlu_corr_loc.arguments, language="ta")
            self.assertEqual(r_loc.data["profile"]["location_name"], "Madurai")
            self.assertEqual(r_loc.data["profile"]["district"], "Madurai")

            nlu_corr_dist_en = SemanticRuleExtractor.parse("Change my district to Thanjavur", ctx)
            self.assertEqual(nlu_corr_dist_en.tool_name, "update_farm_memory")
            r_loc_en = await registry.execute(nlu_corr_dist_en.tool_name, nlu_corr_dist_en.arguments, language="en")
            self.assertEqual(r_loc_en.data["profile"]["district"], "Thanjavur")

            # 3. Clear budget field
            nlu_del_b = SemanticRuleExtractor.parse("Clear my budget", ctx)
            self.assertEqual(nlu_del_b.tool_name, "delete_farm_memory")
            r_del_b = await registry.execute(nlu_del_b.tool_name, nlu_del_b.arguments, language="en")
            self.assertIsNone(r_del_b.data["profile"]["seasonal_budget"])

            # 4. Delete specific plot
            nlu_del_p = SemanticRuleExtractor.parse("Delete East Field plot", ctx)
            self.assertEqual(nlu_del_p.tool_name, "delete_farm_memory")
            r_del_p = await registry.execute(nlu_del_p.tool_name, nlu_del_p.arguments, language="en")
            self.assertEqual(r_del_p.data["plots"], [])

            # 5. Delete entire profile
            nlu_del_all = SemanticRuleExtractor.parse("Delete my farm profile", ctx)
            r_del_all = await registry.execute(nlu_del_all.tool_name, nlu_del_all.arguments, language="en")
            self.assertFalse(r_del_all.data["profile"]["is_configured"])
            self.assertIsNone(r_del_all.data["profile"]["farmer_name"])

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
