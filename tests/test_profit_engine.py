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


class TestDeterministicProfitEngine(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db_path = Path(self.tmpdir.name) / "test_profit.db"
        self.db_patch = patch.object(db, "DB_PATH", self.test_db_path)
        self.db_patch.start()
        db.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.tmpdir.cleanup()

    def _seed_farm_and_household(self):
        # 1. Paddy expenses: 9,000
        db.record_expenses_batch([
            {"item": "Urea", "amount": 3000.0, "category": "fertilizer", "crop": "paddy"},
            {"item": "Weeding Labor", "amount": 6000.0, "category": "labor", "crop": "paddy"},
        ], ledger_scope="farm")

        # 2. Paddy sale: 20 bags (15 qtl) @ 1800 = 36,000 booked, 25,000 received, 11,000 outstanding
        db.record_sale(
            crop="paddy",
            quantity_value=20.0,
            quantity_unit="bags",
            unit_price=1800.0,
            received_amount=25000.0,
            buyer="Murugan",
        )

        # 3. Tomato expenses: 18,000; Tomato sale: 500 kg (5 qtl) @ 25 = 12,500 (Net Loss -5,500)
        db.record_expenses_batch([
            {"item": "Tomato Seeds & Stakes", "amount": 18000.0, "category": "seeds", "crop": "tomato"},
        ], ledger_scope="farm")
        db.record_sale(
            crop="tomato",
            quantity_value=500.0,
            quantity_unit="kg",
            unit_price=25.0,
            received_amount=12500.0,
            buyer="Kovai Mandi",
        )

        # 4. Household expense: 5,000 (must stay strictly isolated!)
        db.record_transaction(
            tx_type="expense",
            amount=5000.0,
            category="household",
            item="Groceries",
            ledger_scope="household",
        )

    def test_01_crop_wise_profit_loss_margin_breakeven_and_cashflow(self):
        """Calculate crop-wise P&L, margin %, break-even price, cash flow, and receivables deterministically."""
        self._seed_farm_and_household()

        async def run_test():
            ctx = SessionContext()
            nlu = await extract_intent_with_llm("பயிர் வாரியான லாப நஷ்ட கணக்கு காட்டு", ctx)
            self.assertEqual(nlu.tool_name, "analyze_farm_profit")

            res = await registry.execute(nlu.tool_name, nlu.arguments, language="ta")
            self.assertEqual(res.status, "success")
            self.assertEqual(res.ui_card["type"], "profit_analysis")

            summary = res.data["realized_summary"]
            # Farm expenses = 9000 + 18000 = 27000 (household 5000 strictly excluded!)
            self.assertEqual(summary["total_expenses"], 27000.0)
            # Booked revenue = 36000 + 12500 = 48500
            self.assertEqual(summary["total_booked_revenue"], 48500.0)
            # Cash received = 25000 + 12500 = 37500
            self.assertEqual(summary["total_realized_cash_received"], 37500.0)
            # Outstanding = 11000
            self.assertEqual(summary["total_outstanding_payments"], 11000.0)
            # Booked P&L = 48500 - 27000 = +21500
            self.assertEqual(summary["total_booked_profit_loss"], 21500.0)
            # Realized Cash Flow = 37500 - 27000 = +10500
            self.assertEqual(summary["total_realized_cash_flow"], 10500.0)
            # Overall margin = 21500 / 48500 = 44.3%
            self.assertEqual(summary["overall_margin_pct"], 44.3)

            by_crop = {r["crop"]: r for r in res.data["crop_breakdown"]}
            # Paddy checks
            paddy = by_crop["paddy"]
            self.assertEqual(paddy["booked_profit"], 27000.0)
            self.assertEqual(paddy["realized_cash_flow"], 16000.0)
            self.assertEqual(paddy["margin_pct"], 75.0)
            self.assertEqual(paddy["break_even_per_quintal"], 600.0)
            self.assertEqual(paddy["break_even_per_kg"], 6.0)
            self.assertEqual(paddy["break_even_per_unit"], 450.0)

            # Tomato loss & break-even checks
            tomato = by_crop["tomato"]
            self.assertEqual(tomato["booked_profit"], -5500.0)
            self.assertEqual(tomato["margin_pct"], -44.0)
            self.assertEqual(tomato["break_even_per_quintal"], 3600.0)
            self.assertEqual(tomato["break_even_per_kg"], 36.0)

        asyncio.run(run_test())

    def test_02_market_selling_proceeds_projection_vs_realized(self):
        """Estimated selling proceeds connect to AGMARKNET rates and stay separated from realized cash."""
        self._seed_farm_and_household()

        async def run_test():
            ctx = SessionContext()
            utt = "என்னிடம் 10 குவிண்டால் நெல் உள்ளது விற்றால் எவ்வளவு கிடைக்கும்?"
            nlu = SemanticRuleExtractor.parse(utt, ctx)
            self.assertEqual(nlu.tool_name, "analyze_farm_profit")
            self.assertEqual(nlu.arguments.get("crop"), "paddy")
            self.assertEqual(nlu.arguments.get("projected_qty_value"), 10.0)

            with patch.dict(os.environ, {"DATA_GOV_API_KEY": ""}):
                res = await registry.execute(nlu.tool_name, nlu.arguments, language="ta")
                self.assertEqual(res.status, "success")

                # Realized cash received for paddy must stay strictly 25,000
                self.assertEqual(res.data["realized_summary"]["total_realized_cash_received"], 25000.0)

                # Projection must use AGMARKNET paddy price (2420/qtl * 10 qtl = 24,200)
                proj = res.data["projection"]
                self.assertTrue(proj["is_projection"])
                self.assertEqual(proj["market_modal_per_quintal"], 2420)
                self.assertEqual(proj["estimated_selling_proceeds"], 24200.0)
                self.assertEqual(proj["projected_total_revenue"], 36000.0 + 24200.0)
                self.assertEqual(proj["projected_net_profit"], 60200.0 - 9000.0)
                self.assertIn("கணிப்பு (Projection)", res.spoken_text_ta)

        asyncio.run(run_test())

    def test_03_never_invent_missing_costs_and_contextual_charts(self):
        """Missing recorded costs are flagged truthfully (never invented) and charts adapt to query focus."""
        # Seed a Banana sale with zero Banana expenses recorded
        db.record_sale(
            crop="banana",
            quantity_value=20.0,
            quantity_unit="bunches",
            unit_price=400.0,
            received_amount=8000.0,
            buyer="Trichy Trader",
        )

        async def run_test():
            ctx = SessionContext()
            nlu = SemanticRuleExtractor.parse("பணப்புழக்கம் சார்ட் காட்டு", ctx)
            self.assertEqual(nlu.tool_name, "analyze_farm_profit")
            self.assertEqual(nlu.arguments.get("chart_focus"), "cash_flow")

            res = await registry.execute(nlu.tool_name, nlu.arguments, language="ta")
            summary = res.data["realized_summary"]
            self.assertIn("banana", summary["missing_cost_crops"])
            self.assertEqual(summary["total_expenses"], 0.0)
            self.assertEqual(res.data["crop_breakdown"][0]["has_missing_costs"], True)
            self.assertEqual(res.data["charts"]["focus"], "cash_flow")
            self.assertIn("செலவுப் பதிவுகள் இல்லாததால்", res.spoken_text_ta)

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
