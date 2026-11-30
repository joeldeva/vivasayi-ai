import sys
import os
import asyncio
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.abspath("backend"))

from app import db
from app.tools.sales_parser import parse_sale_utterance, is_household_utterance
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor, extract_intent_with_llm


class TestVoiceSalesAndRevenueTracking(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db_path = Path(self.tmpdir.name) / "test_sales.db"
        self.db_patch = patch.object(db, "DB_PATH", self.test_db_path)
        self.db_patch.start()
        db.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.tmpdir.cleanup()

    def test_01_deterministic_sale_extraction_tamil_and_english(self):
        """Extract crop, quantity, unit price, total, buyer, date, received, and balance."""
        yesterday = (datetime.now().date() - timedelta(days=1)).strftime("%Y-%m-%d")
        today = datetime.now().date().strftime("%Y-%m-%d")

        # Tamil partial-payment sale
        ta_utt = "நேற்று வியாபாரி முருகனிடம் 20 மூட்டை நெல் ஒரு மூட்டை 1800 ரூபாய்க்கு விற்றேன், 25000 ரூபாய் பெற்றேன்"
        p_ta = parse_sale_utterance(ta_utt)
        self.assertEqual(p_ta["crop"], "paddy")
        self.assertEqual(p_ta["quantity_value"], 20.0)
        self.assertEqual(p_ta["quantity_unit"], "bags")
        self.assertEqual(p_ta["unit_price"], 1800.0)
        self.assertEqual(p_ta["total_amount"], 36000.0)
        self.assertEqual(p_ta["received_amount"], 25000.0)
        self.assertEqual(p_ta["outstanding_balance"], 11000.0)
        self.assertEqual(p_ta["buyer"], "முருகன்")
        self.assertEqual(p_ta["sale_date"], yesterday)

        # English credit sale
        en_utt = "Sold 500 kg tomato to Kovai Mandi at 30 per kg today on credit"
        p_en = parse_sale_utterance(en_utt)
        self.assertEqual(p_en["crop"], "tomato")
        self.assertEqual(p_en["quantity_value"], 500.0)
        self.assertEqual(p_en["quantity_unit"], "kg")
        self.assertEqual(p_en["unit_price"], 30.0)
        self.assertEqual(p_en["total_amount"], 15000.0)
        self.assertEqual(p_en["received_amount"], 0.0)
        self.assertEqual(p_en["outstanding_balance"], 15000.0)
        self.assertEqual(p_en["buyer"], "Kovai Mandi")
        self.assertEqual(p_en["sale_date"], today)

    def test_02_confirm_before_saving_partial_payments_unpaid_and_corrections(self):
        """Confirm sale before write, apply partial payment, query unpaid sales, and correct unit price."""
        async def run_test():
            ctx = SessionContext()

            # 1. Record partial sale (Murugan: 20 bags paddy @ 1800 = 36000, paid 25000, bal 11000)
            u1 = "நேற்று வியாபாரி முருகனிடம் 20 மூட்டை நெல் ஒரு மூட்டை 1800 ரூபாய்க்கு விற்றேன், 25000 ரூபாய் பெற்றேன்"
            nlu1 = await extract_intent_with_llm(u1, ctx)
            self.assertEqual(nlu1.tool_name, "record_sale")

            step1 = await registry.execute(nlu1.tool_name, nlu1.arguments, confirmed=False, language="ta")
            self.assertEqual(step1.status, "needs_confirmation")
            self.assertTrue(step1.ui_card["data"]["is_sale"])
            self.assertEqual(step1.ui_card["data"]["total_amount"], 36000.0)
            self.assertEqual(step1.ui_card["data"]["outstanding_balance"], 11000.0)
            ctx.pending_action = step1.pending_action

            # Confirm
            c1 = await registry.execute(ctx.pending_action["tool_name"], ctx.pending_action["arguments"], confirmed=True, language="ta")
            ctx.clear_pending_action()
            self.assertEqual(c1.status, "success")
            self.assertEqual(c1.ui_card["type"], "revenue_ledger")
            self.assertEqual(c1.ui_card["data"]["payment_summary"]["total_revenue"], 36000.0)
            self.assertEqual(c1.ui_card["data"]["payment_summary"]["total_outstanding"], 11000.0)

            # 2. Record second sale on credit (Kovai Mandi: 500kg tomato @ 30 = 15000 unpaid)
            u2 = "Sold 500 kg tomato to Kovai Mandi at 30 per kg today on credit"
            nlu2 = await extract_intent_with_llm(u2, ctx)
            s2_conf = await registry.execute(nlu2.tool_name, nlu2.arguments, confirmed=False, language="en")
            await registry.execute(s2_conf.pending_action["tool_name"], s2_conf.pending_action["arguments"], confirmed=True, language="en")

            # 3. Apply partial payment from Murugan (₹6,000)
            u_pay = "வியாபாரி முருகனிடமிருந்து 6000 ரூபாய் பாக்கி பணம் வந்தது"
            nlu_pay = SemanticRuleExtractor.parse(u_pay, ctx)
            self.assertEqual(nlu_pay.tool_name, "record_sale_payment")
            pay_req = await registry.execute(nlu_pay.tool_name, nlu_pay.arguments, language="ta")
            self.assertEqual(pay_req.status, "needs_confirmation")
            res_pay = await registry.execute(
                pay_req.pending_action["tool_name"],
                pay_req.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(res_pay.ui_card["badge"], "PAYMENT UPDATED")
            # Total outstanding: (11000 - 6000) + 15000 = 20000
            self.assertEqual(res_pay.ui_card["data"]["payment_summary"]["total_outstanding"], 20000.0)

            # 4. Query unpaid sales ("நிலுவை பாக்கி விற்பனைகள் காட்டு")
            nlu_unpaid = SemanticRuleExtractor.parse("நிலுவை பாக்கி விற்பனைகள் காட்டு", ctx)
            self.assertEqual(nlu_unpaid.tool_name, "query_sales_revenue")
            res_unpaid = await registry.execute(nlu_unpaid.tool_name, nlu_unpaid.arguments, language="ta")
            self.assertEqual(res_unpaid.ui_card["badge"], "UNPAID & PARTIAL")
            self.assertEqual(res_unpaid.ui_card["data"]["payment_summary"]["sale_count"], 2)
            self.assertEqual(res_unpaid.ui_card["data"]["payment_summary"]["total_outstanding"], 20000.0)

            # 5. Correct last sale's unit price ("கடைசி விற்பனை விலையை 35 ஆக மாற்று") -> 500 * 35 = 17500
            nlu_corr = SemanticRuleExtractor.parse("கடைசி விற்பனை விலையை 35 ஆக மாற்று", ctx)
            self.assertEqual(nlu_corr.tool_name, "correct_sale")
            corr_req = await registry.execute(nlu_corr.tool_name, nlu_corr.arguments, language="ta")
            self.assertEqual(corr_req.status, "needs_confirmation")
            res_corr = await registry.execute(
                corr_req.pending_action["tool_name"],
                corr_req.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(res_corr.ui_card["badge"], "SALE CORRECTED")
            # Updated revenue: 36000 + 17500 = 53500
            self.assertEqual(res_corr.ui_card["data"]["payment_summary"]["total_revenue"], 53500.0)

            # 6. Historical query filtered by crop ("நெல் விற்பனை வரலாறு காட்டு")
            nlu_hist = SemanticRuleExtractor.parse("நெல் விற்பனை வரலாறு காட்டு", ctx)
            res_hist = await registry.execute(nlu_hist.tool_name, nlu_hist.arguments, language="ta")
            self.assertEqual(res_hist.ui_card["data"]["payment_summary"]["sale_count"], 1)
            self.assertEqual(res_hist.ui_card["data"]["payment_summary"]["total_revenue"], 36000.0)

        asyncio.run(run_test())

    def test_03_farm_vs_household_finances_strictly_separate(self):
        """Household expenses are isolated from farm expenses, sales, and net profit."""
        async def run_test():
            ctx = SessionContext()

            # Record a farm sale (₹36,000)
            await registry.execute(
                "record_sale",
                {
                    "crop": "paddy",
                    "quantity_value": 20,
                    "quantity_unit": "bags",
                    "unit_price": 1800,
                    "received_amount": 36000,
                    "buyer": "Murugan",
                },
                confirmed=True,
                language="ta",
            )

            # Record a farm expense (₹2,000)
            await registry.execute(
                "record_expenses_batch",
                {"entries": [{"item": "Urea", "amount": 2000.0, "category": "fertilizer", "crop": "paddy"}]},
                confirmed=True,
                language="ta",
            )

            # Record a household expense (₹1,200 groceries)
            hh_utt = "வீட்டு செலவு மளிகை 1200 ரூபாய் வாங்கினேன்"
            self.assertTrue(is_household_utterance(hh_utt))
            nlu_hh = await extract_intent_with_llm(hh_utt, ctx)
            self.assertEqual(nlu_hh.tool_name, "record_household_expense")

            hh_conf = await registry.execute(nlu_hh.tool_name, nlu_hh.arguments, confirmed=False, language="ta")
            self.assertEqual(hh_conf.status, "needs_confirmation")
            hh_saved = await registry.execute(
                hh_conf.pending_action["tool_name"],
                hh_conf.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(hh_saved.ui_card["badge"], "HOUSEHOLD (SEPARATE)")

            # Assert farm ledger is completely isolated from household ₹1,200
            farm_summary = db.get_financial_summary(ledger_scope="farm")
            self.assertEqual(farm_summary["total_sales"], 36000.0)
            self.assertEqual(farm_summary["total_expenses"], 2000.0)
            self.assertEqual(farm_summary["net_profit"], 34000.0)

            # Assert household ledger only contains household ₹1,200
            hh_res = await registry.execute("query_household_finances", {}, language="ta")
            self.assertEqual(hh_res.ui_card["data"]["total_amount"], 1200.0)
            self.assertEqual(hh_res.ui_card["data"]["record_count"], 1)

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
