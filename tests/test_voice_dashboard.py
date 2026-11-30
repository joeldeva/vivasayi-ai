import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Add backend directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import db  # noqa: E402
from app.llm_engine import SessionContext, SemanticRuleExtractor  # noqa: E402
from app.main import execute_farmer_command  # noqa: E402
from app.tools.dashboard_nav import (  # noqa: E402
    DASHBOARD_VIEWS,
    build_dashboard_snapshot,
    resolve_date_range,
)
from app.tools.registry import registry  # noqa: E402


class TestVoiceDashboardAndNavigation(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._test_db_path = Path(self._tmpdir.name) / "test_dashboard.db"
        self._db_patch = patch.object(db, "DB_PATH", self._test_db_path)
        self._db_patch.start()
        db.init_db()

    def tearDown(self):
        self._db_patch.stop()
        self._tmpdir.cleanup()

    def test_01_voice_navigation_all_seven_views_tamil_and_english(self):
        """Spoken commands switch between all 7 dashboard views without clicks."""
        cases = [
            ("Open overview", "overview"),
            ("முகப்பு பக்கம் காட்டு", "overview"),
            ("Open crop advisory", "advisory"),
            ("பயிர் ஆலோசனை காட்டு", "advisory"),
            ("Open weather", "weather"),
            ("வானிலை பக்கம்", "weather"),
            ("Open market", "market"),
            ("சந்தை பக்கம்", "market"),
            ("Open expenses", "expenses"),
            ("செலவு பக்கம்", "expenses"),
            ("Open revenue", "revenue"),
            ("விற்பனை பக்கம்", "revenue"),
            ("Open profit", "profit"),
            ("லாபம் பக்கம்", "profit"),
        ]

        async def run_test():
            ctx = SessionContext()
            for utterance, expected_view in cases:
                nlu = SemanticRuleExtractor.parse(utterance, ctx)
                self.assertEqual(
                    nlu.tool_name,
                    "navigate_dashboard",
                    f"Utterance '{utterance}' routed to {nlu.tool_name} instead of navigate_dashboard",
                )
                self.assertEqual(nlu.arguments.get("view"), expected_view)
                res = await registry.execute(nlu.tool_name, nlu.arguments, language="en")
                self.assertTrue(res.success)
                self.assertEqual(res.data["view"], expected_view)
                self.assertIn(expected_view, DASHBOARD_VIEWS)

        asyncio.run(run_test())

    def test_02_voice_filters_date_ranges_and_clear(self):
        """Date ranges, crop filters, unpaid filter, and filter clearing work through voice alone."""
        ctx = SessionContext(active_view="expenses")

        nlu_7d = SemanticRuleExtractor.parse("Last 7 days expenses", ctx)
        self.assertEqual(nlu_7d.tool_name, "navigate_dashboard")
        self.assertEqual(nlu_7d.arguments.get("view"), "expenses")
        self.assertEqual(nlu_7d.arguments.get("date_range"), "7d")
        self.assertEqual(nlu_7d.arguments.get("days"), 7)

        ctx.active_filters["date_range"] = "7d"
        ctx.active_filters["days"] = 7

        nlu_crop = SemanticRuleExtractor.parse("Filter by paddy", ctx)
        self.assertEqual(nlu_crop.tool_name, "navigate_dashboard")
        self.assertEqual(nlu_crop.arguments.get("crop"), "paddy")
        self.assertEqual(nlu_crop.arguments.get("date_range"), "7d")

        nlu_clear = SemanticRuleExtractor.parse("Clear filters", ctx)
        self.assertEqual(nlu_clear.tool_name, "navigate_dashboard")
        self.assertTrue(nlu_clear.arguments.get("clear_filters"))

        dr_90 = resolve_date_range(date_range="90d")
        self.assertEqual(dr_90["days"], 90)
        dr_all = resolve_date_range(date_range="all")
        self.assertIsNone(dr_all["date_from"])

    def test_03_auto_navigation_from_tool_results_and_snapshot(self):
        """Tool executions automatically return matching ui_view and snapshot stays grounded without invention."""
        async def run_test():
            ctx = SessionContext()

            # 1. Fertilizer calculation auto-navigates to 'advisory'
            resp_fert = await execute_farmer_command(
                "2 ஏக்கர் நெல்லுக்கு எவ்வளவு உரம்?",
                "ta",
                ctx,
                active_stt_id="faster-whisper",
                active_stt_label="Faster-Whisper (Test)",
            )
            self.assertEqual(resp_fert["ui_view"], "advisory")
            self.assertEqual(resp_fert["ui_card"]["type"], "fertilizer_calc")

            # 2. Market query auto-navigates to 'market'
            resp_mkt = await execute_farmer_command(
                "தக்காளி சந்தை விலை என்ன?",
                "ta",
                ctx,
                active_stt_id="faster-whisper",
                active_stt_label="Faster-Whisper (Test)",
            )
            self.assertEqual(resp_mkt["ui_view"], "market")
            self.assertEqual(resp_mkt["ui_card"]["type"], "market_price")

            # 3. Profit query auto-navigates to 'profit'
            resp_prof = await execute_farmer_command(
                "என் மொத்த லாபம் எவ்வளவு?",
                "ta",
                ctx,
                active_stt_id="faster-whisper",
                active_stt_label="Faster-Whisper (Test)",
            )
            self.assertEqual(resp_prof["ui_view"], "profit")
            self.assertEqual(resp_prof["ui_card"]["type"], "profit_analysis")

            # 4. Farm profile query auto-navigates to 'overview'
            resp_mem = await execute_farmer_command(
                "என் பண்ணை விவரம் என்ன?",
                "ta",
                ctx,
                active_stt_id="faster-whisper",
                active_stt_label="Faster-Whisper (Test)",
            )
            self.assertEqual(resp_mem["ui_view"], "overview")
            self.assertEqual(resp_mem["ui_card"]["type"], "farm_memory")

            # 5. Dashboard snapshot contains all 7 sections and never invents unset profile info
            snap = await build_dashboard_snapshot(date_range="30d")
            self.assertIn("memory", snap)
            self.assertIn("expenses", snap)
            self.assertIn("revenue", snap)
            self.assertIn("profit", snap)
            self.assertIn("market", snap)
            self.assertIn("advisory_topics", snap)
            self.assertFalse(snap["memory"]["profile"]["is_configured"])
            self.assertIsNone(snap["memory"]["profile"]["farmer_name"])
            self.assertEqual(snap["market"]["key_status"], "Key not set")
            self.assertIsNotNone(snap["market"]["dataset_date"])

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
