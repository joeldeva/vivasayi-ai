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
from app.tools.expense_parser import extract_multiple_expenses, parse_transaction_date
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor, extract_intent_with_llm


class TestVoiceExpenseBookkeeping(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db_path = Path(self.tmpdir.name) / "test_bookkeeping.db"
        self.db_patch = patch.object(db, "DB_PATH", self.test_db_path)
        self.db_patch.start()
        db.init_db()

    def tearDown(self):
        self.db_patch.stop()
        self.tmpdir.cleanup()

    def test_01_multi_expense_extraction_tamil_and_english(self):
        """Extract multiple expenses including item, amount, category, crop, and transaction date."""
        yesterday = (datetime.now().date() - timedelta(days=1)).strftime("%Y-%m-%d")
        today = datetime.now().date().strftime("%Y-%m-%d")

        # Tamil multi-expense utterance
        ta_text = "நேற்று நெல்லுக்கு யூரியா 1200 ரூபாய், களை எடுப்பு கூலி 2500 ரூபாய், டீசல் 800 ரூபாய் செலவு பண்ணேன்"
        parsed_ta = extract_multiple_expenses(ta_text)
        self.assertEqual(len(parsed_ta["ambiguous"]), 0)
        self.assertEqual(len(parsed_ta["entries"]), 3)

        self.assertEqual(parsed_ta["entries"][0]["category"], "fertilizer")
        self.assertEqual(parsed_ta["entries"][0]["amount"], 1200.0)
        self.assertEqual(parsed_ta["entries"][0]["crop"], "paddy")
        self.assertEqual(parsed_ta["entries"][0]["transaction_date"], yesterday)

        self.assertEqual(parsed_ta["entries"][1]["category"], "labor")
        self.assertEqual(parsed_ta["entries"][1]["amount"], 2500.0)

        self.assertEqual(parsed_ta["entries"][2]["category"], "machinery_fuel")
        self.assertEqual(parsed_ta["entries"][2]["amount"], 800.0)

        # English multi-expense utterance
        en_text = "Bought tomato seeds for 1500, DAP fertilizer 2400 and pesticide spray 950 today"
        parsed_en = extract_multiple_expenses(en_text)
        self.assertEqual(len(parsed_en["entries"]), 3)
        self.assertEqual(parsed_en["entries"][0]["category"], "seeds")
        self.assertEqual(parsed_en["entries"][0]["crop"], "tomato")
        self.assertEqual(parsed_en["entries"][0]["transaction_date"], today)
        self.assertEqual(parsed_en["entries"][1]["category"], "fertilizer")
        self.assertEqual(parsed_en["entries"][2]["category"], "pesticide")

    def test_02_ambiguity_clarification_before_confirmation(self):
        """Ambiguous expenses (missing amount or missing item) trigger clarification before read-back."""
        async def run_test():
            ctx = SessionContext()

            # Case A: Item named without amount ("டீசல் வாங்கினேன்")
            u1 = "நெல்லுக்கு யூரியா 1200 ரூபாய் மற்றும் டீசல் வாங்கினேன்"
            nlu1 = SemanticRuleExtractor.parse(u1, ctx)
            res1 = await registry.execute(nlu1.tool_name, nlu1.arguments, language="ta")
            self.assertEqual(res1.status, "needs_clarification")
            self.assertIn("டீசல்", res1.spoken_text_ta)
            ctx.pending_expense_clarification = res1.pending_action

            # Farmer clarifies missing amount: "800 ரூபாய்"
            nlu2 = SemanticRuleExtractor.parse("800 ரூபாய்", ctx)
            self.assertEqual(nlu2.tool_name, "record_expenses_batch")
            res2 = await registry.execute(nlu2.tool_name, nlu2.arguments, language="ta")
            self.assertEqual(res2.status, "needs_confirmation")
            self.assertEqual(res2.ui_card["data"]["batch_total"], 2000.0)
            self.assertEqual(len(res2.ui_card["data"]["entries"]), 2)

            # Case B: Generic expense without item ("1500 ரூபாய் செலவு பண்ணேன்")
            ctx_b = SessionContext()
            nlu_b1 = SemanticRuleExtractor.parse("1500 ரூபாய் செலவு பண்ணேன்", ctx_b)
            res_b1 = await registry.execute(nlu_b1.tool_name, nlu_b1.arguments, language="ta")
            self.assertEqual(res_b1.status, "needs_clarification")
            self.assertIn("எதற்காக", res_b1.spoken_text_ta)
            ctx_b.pending_expense_clarification = res_b1.pending_action

            nlu_b2 = SemanticRuleExtractor.parse("உரம்", ctx_b)
            res_b2 = await registry.execute(nlu_b2.tool_name, nlu_b2.arguments, language="ta")
            self.assertEqual(res_b2.status, "needs_confirmation")
            self.assertEqual(res_b2.ui_card["data"]["batch_total"], 1500.0)

        asyncio.run(run_test())

    def test_03_atomic_batch_save_duplicate_prevention_and_summary(self):
        """Read back entries, save confirmed batch atomically, prevent duplicates, and render summaries."""
        async def run_test():
            ctx = SessionContext()
            utterance = "நேற்று நெல்லுக்கு யூரியா 1200 ரூபாய், களை எடுப்பு கூலி 2500 ரூபாய், டீசல் 800 ரூபாய் செலவு பண்ணேன்"

            # Step 1: Parse & Read-back
            nlu = await extract_intent_with_llm(utterance, ctx)
            self.assertEqual(nlu.tool_name, "record_expenses_batch")
            step1 = await registry.execute(nlu.tool_name, nlu.arguments, confirmed=False, language="ta")
            self.assertEqual(step1.status, "needs_confirmation")
            self.assertEqual(step1.ui_card["data"]["batch_total"], 4500.0)
            self.assertIn("₹4,500", step1.spoken_text_ta)
            ctx.pending_action = step1.pending_action

            # Step 2: Confirm ("ஆம் பதிவு செய்")
            confirm_nlu = await extract_intent_with_llm("ஆம் பதிவு செய்", ctx)
            self.assertTrue(confirm_nlu.is_confirmation_response)
            self.assertEqual(confirm_nlu.confirmation_action, "confirm")

            step2 = await registry.execute(
                ctx.pending_action["tool_name"],
                ctx.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            ctx.clear_pending_action()

            self.assertEqual(step2.status, "success")
            self.assertEqual(step2.ui_card["type"], "expense_ledger")
            self.assertEqual(step2.ui_card["badge"], "ATOMICALLY SAVED")
            data = step2.ui_card["data"]
            self.assertEqual(data["total_amount"], 4500.0)
            self.assertEqual(data["record_count"], 3)
            self.assertEqual(len(data["category_summary"]), 3)

            # Step 3: Repeat same utterance & confirm -> Duplicate Prevention!
            nlu_dup = await extract_intent_with_llm(utterance, ctx)
            step_dup1 = await registry.execute(nlu_dup.tool_name, nlu_dup.arguments, confirmed=False, language="ta")
            step_dup2 = await registry.execute(
                step_dup1.pending_action["tool_name"],
                step_dup1.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(step_dup2.ui_card["badge"], "DUPLICATE PREVENTED")
            self.assertEqual(step_dup2.ui_card["data"]["total_amount"], 4500.0)
            self.assertEqual(step_dup2.ui_card["data"]["record_count"], 3)

        asyncio.run(run_test())

    def test_04_search_filter_correction_deletion_and_undo(self):
        """Support spoken search, category/crop/date filtering, correction, deletion, and undo."""
        async def run_test():
            # Seed batch atomically
            utterance = "நேற்று நெல்லுக்கு யூரியா 1200 ரூபாய், களை எடுப்பு கூலி 2500 ரூபாய், டீசல் 800 ரூபாய் செலவு பண்ணேன்"
            parsed = extract_multiple_expenses(utterance)
            res_seed = await registry.execute("record_expenses_batch", {"entries": parsed["entries"]}, confirmed=True, language="ta")
            self.assertEqual(res_seed.ui_card["data"]["total_amount"], 4500.0)

            ctx = SessionContext()

            # 1. Filter by category ("உர செலவு எவ்வளவு?")
            nlu_cat = SemanticRuleExtractor.parse("உர செலவு எவ்வளவு?", ctx)
            self.assertEqual(nlu_cat.tool_name, "query_expenses")
            res_cat = await registry.execute(nlu_cat.tool_name, nlu_cat.arguments, language="ta")
            self.assertEqual(res_cat.ui_card["type"], "expense_ledger")
            self.assertEqual(res_cat.ui_card["data"]["total_amount"], 1200.0)
            self.assertEqual(res_cat.ui_card["data"]["record_count"], 1)

            # 2. Filter by crop & date ("நேற்று நெல் செலவு பட்டியல் காட்டு")
            nlu_crop_date = SemanticRuleExtractor.parse("நேற்று நெல் செலவு பட்டியல் காட்டு", ctx)
            res_cd = await registry.execute(nlu_crop_date.tool_name, nlu_crop_date.arguments, language="ta")
            self.assertEqual(res_cd.ui_card["data"]["total_amount"], 4500.0)
            self.assertEqual(res_cd.ui_card["data"]["record_count"], 3)

            # 3. Spoken correction ("டீசல் செலவை 950 ரூபாயாக மாற்று")
            nlu_edit = SemanticRuleExtractor.parse("டீசல் செலவை 950 ரூபாயாக மாற்று", ctx)
            self.assertEqual(nlu_edit.tool_name, "correct_expense")
            edit_req = await registry.execute(nlu_edit.tool_name, nlu_edit.arguments, language="ta")
            self.assertEqual(edit_req.status, "needs_confirmation")
            res_edit = await registry.execute(
                edit_req.pending_action["tool_name"],
                edit_req.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(res_edit.ui_card["badge"], "CORRECTED")
            self.assertEqual(res_edit.ui_card["data"]["total_amount"], 4650.0)

            # 4. Undo correction ("திரும்பப் பெறு") -> back to 4500.0
            nlu_undo1 = SemanticRuleExtractor.parse("திரும்பப் பெறு", ctx)
            self.assertEqual(nlu_undo1.tool_name, "undo_bookkeeping")
            res_undo1 = await registry.execute(nlu_undo1.tool_name, nlu_undo1.arguments, language="ta")
            self.assertEqual(res_undo1.ui_card["badge"], "UNDO APPLIED")
            self.assertEqual(res_undo1.ui_card["data"]["total_amount"], 4500.0)

            # 5. Spoken deletion ("டீசல் பதிவை நீக்கு") -> total drops by 800 to 3700.0
            nlu_del = SemanticRuleExtractor.parse("டீசல் பதிவை நீக்கு", ctx)
            self.assertEqual(nlu_del.tool_name, "delete_expense")
            del_req = await registry.execute(nlu_del.tool_name, nlu_del.arguments, language="ta")
            self.assertEqual(del_req.status, "needs_confirmation")
            res_del = await registry.execute(
                del_req.pending_action["tool_name"],
                del_req.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(res_del.ui_card["badge"], "DELETED (UNDO READY)")
            self.assertEqual(res_del.ui_card["data"]["total_amount"], 3700.0)
            self.assertEqual(res_del.ui_card["data"]["record_count"], 2)

            # 6. Undo deletion ("undo") -> restores diesel, total returns to 4500.0
            nlu_undo2 = SemanticRuleExtractor.parse("undo", ctx)
            res_undo2 = await registry.execute(nlu_undo2.tool_name, nlu_undo2.arguments, language="ta")
            self.assertEqual(res_undo2.ui_card["data"]["total_amount"], 4500.0)
            self.assertEqual(res_undo2.ui_card["data"]["record_count"], 3)

            # 7. Undo initial batch insert ("திரும்பப் பெறு") -> rolls back all 3 entries
            res_undo3 = await registry.execute("undo_bookkeeping", {}, language="ta")
            self.assertEqual(res_undo3.ui_card["data"]["total_amount"], 0.0)
            self.assertEqual(res_undo3.ui_card["data"]["record_count"], 0)

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
