import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import db  # noqa: E402
from app import gemini_service  # noqa: E402
from app import whisper_engine  # noqa: E402
from app.llm_engine import SessionContext, SemanticRuleExtractor, extract_intent_with_llm  # noqa: E402
from app.main import execute_farmer_command, resolve_stt_provider  # noqa: E402


class TestEndToEndSystem(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_path = Path(self._tmpdir.name) / "test_e2e.db"
        self._db_patch = patch.object(db, "DB_PATH", self._db_path)
        self._db_patch.start()
        db.init_db()

    def tearDown(self):
        self._db_patch.stop()
        self._tmpdir.cleanup()

    def test_01_bilingual_and_tanglish_voice_pipeline_and_arithmetic(self):
        """
        End-to-end flow: Tamil/English/Tanglish commands -> farm memory -> multi-expense ->
        confirm -> correction -> sales -> partial payment -> profit arithmetic -> DB reload.
        """
        async def run_e2e():
            ctx = SessionContext()
            stt = ("faster-whisper", "Faster-Whisper (Test)")

            # 1. Store farm profile & plot in Tamil/English
            r_mem = await execute_farmer_command(
                "My name is Kumar, I am from Thanjavur, I have 3 acres paddy in Kaveri plot",
                "en",
                ctx,
                *stt,
            )
            self.assertEqual(r_mem["ui_view"], "overview")
            self.assertEqual(r_mem["ui_card"]["data"]["profile"]["farmer_name"], "Kumar")
            self.assertEqual(r_mem["ui_card"]["data"]["profile"]["district"], "Thanjavur")

            # 2. Multi-expense in Tanglish
            r_exp_req = await execute_farmer_command(
                "Paddy ku urea 1200 rs and coolie 800 rs spent yesterday",
                "en",
                ctx,
                *stt,
            )
            self.assertEqual(r_exp_req["ui_view"], "expenses")
            self.assertTrue(r_exp_req["pending_confirmation"])

            # Confirm batch expense write
            r_exp_ok = await execute_farmer_command("சரி", "ta", ctx, *stt)
            self.assertFalse(r_exp_ok["pending_confirmation"])
            self.assertEqual(r_exp_ok["ui_card"]["data"]["total_amount"], 2000.0)

            # Correct urea expense from 1200 to 1500
            r_corr_req = await execute_farmer_command(
                "Change urea amount to 1500 rupees",
                "en",
                ctx,
                *stt,
            )
            self.assertTrue(r_corr_req["pending_confirmation"])
            r_corr = await execute_farmer_command("yes", "en", ctx, *stt)
            self.assertEqual(r_corr["ui_view"], "expenses")
            self.assertEqual(r_corr["ui_card"]["data"]["total_amount"], 2300.0)

            # 3. Record farm sale with partial payment (10 quintal @ 2200 = 22000; received 15000; balance 7000)
            r_sale_req = await execute_farmer_command(
                "Sold 10 quintals paddy at 2200 per quintal to Ramesh, received 15000 rupees",
                "en",
                ctx,
                *stt,
            )
            self.assertEqual(r_sale_req["ui_view"], "revenue")
            self.assertTrue(r_sale_req["pending_confirmation"])

            r_sale_ok = await execute_farmer_command("yes confirm", "en", ctx, *stt)
            self.assertFalse(r_sale_ok["pending_confirmation"])
            rev_summary = r_sale_ok["ui_card"]["data"]["payment_summary"]
            self.assertEqual(rev_summary["total_revenue"], 22000.0)
            self.assertEqual(rev_summary["total_received"], 15000.0)
            self.assertEqual(rev_summary["total_outstanding"], 7000.0)

            # Record partial payment of 2000 -> received 17000, balance 5000
            r_pay_req = await execute_farmer_command(
                "Ramesh gave 2000 rupees balance payment",
                "en",
                ctx,
                *stt,
            )
            self.assertTrue(r_pay_req["pending_confirmation"])
            r_pay = await execute_farmer_command("confirm", "en", ctx, *stt)
            self.assertEqual(r_pay["ui_view"], "revenue")
            self.assertEqual(r_pay["ui_card"]["data"]["payment_summary"]["total_received"], 17000.0)
            self.assertEqual(r_pay["ui_card"]["data"]["payment_summary"]["total_outstanding"], 5000.0)

            # 4. Deterministic Profit Engine Check: revenue 22000 - expenses 2300 = 19700 booked profit; cash flow 17000 - 2300 = 14700
            r_prof = await execute_farmer_command("என் மொத்த லாபம் எவ்வளவு?", "ta", ctx, *stt)
            self.assertEqual(r_prof["ui_view"], "profit")
            prof = r_prof["ui_card"]["data"]["realized_summary"]
            self.assertEqual(prof["total_expenses"], 2300.0)
            self.assertEqual(prof["total_booked_revenue"], 22000.0)
            self.assertEqual(prof["total_booked_profit_loss"], 19700.0)
            self.assertEqual(prof["total_realized_cash_flow"], 14700.0)
            self.assertEqual(prof["total_outstanding_payments"], 5000.0)

            # 5. Simulate fresh session restart -> SQLite hydration + fertilizer auto-acreage (3.0 ac)
            ctx_restarted = SessionContext()
            ctx_restarted.hydrate_from_farm_memory()
            self.assertEqual(ctx_restarted.last_district, "Thanjavur")
            self.assertEqual(ctx_restarted.get_saved_acreage("paddy"), 3.0)

            r_fert = await execute_farmer_command("நெல்லுக்கு எவ்வளவு உரம் போடணும்?", "ta", ctx_restarted, *stt)
            self.assertEqual(r_fert["ui_view"], "advisory")
            self.assertEqual(r_fert["ui_card"]["data"]["acreage"], 3.0)

            # 6. Voice-controlled filter & navigation (Tanglish/English/Tamil)
            r_nav = await execute_farmer_command("Open overview", "en", ctx_restarted, *stt)
            self.assertEqual(r_nav["ui_view"], "overview")
            self.assertEqual(r_nav["ui_card"]["data"]["profile"]["farmer_name"], "Kumar")

        asyncio.run(run_e2e())

    def test_02_missing_keys_offline_failures_and_local_stt_discovery(self):
        """Missing keys report 'Key not set' cleanly; offline failures never crash or hallucinate."""
        async def run_resilience():
            ctx = SessionContext()
            stt = ("faster-whisper", "Faster-Whisper (Test)")

            # Missing WISPR_API_KEY, DATA_GOV_API_KEY, and GEMINI_API_KEY (true zero-config state)
            with patch.dict(os.environ, {"WISPR_API_KEY": "", "DATA_GOV_API_KEY": "", "GEMINI_API_KEY": ""}):
                gemini_service.reset_gemini_state()
                active_id, _, details = resolve_stt_provider()
                self.assertIn(active_id, ("faster-whisper", "webspeech"))
                self.assertNotEqual(details.get("key_status"), "configured")

                r_mkt = await execute_farmer_command("Tomato market price enna?", "en", ctx, *stt)
                self.assertEqual(r_mkt["ui_view"], "market")
                self.assertEqual(r_mkt["ui_card"]["data"]["api_key_status"], "Key not set")
                self.assertIn("key not set", r_mkt["text"].lower())

            # Local faster-whisper engine status & safe handling on silent PCM
            w_info = whisper_engine.get_info()
            self.assertIn("available", w_info)
            if whisper_engine.is_available():
                res = whisper_engine.transcribe_pcm(b"\x00" * 6400, language="auto")
                self.assertIn("text", res)

            # Offline Open-Meteo API failure -> falls back cleanly without crashing
            with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=httpx.ConnectError("Network down"))):
                r_w = await execute_farmer_command("Madurai weather eppadi irukku?", "en", ctx, *stt)
                self.assertEqual(r_w["ui_view"], "weather")
                self.assertTrue(r_w["ui_card"] is not None)
                self.assertTrue(len(r_w["text"]) > 10)

            # Unknown crop symptom -> strict non-hallucination with Kisan Call Centre helpline
            r_rag = await execute_farmer_command(
                "வாழை அறுவடைப் பருவம் மதுரை விசித்திரமான நீல நிற ஊதா வைரஸ் நோய்",
                "ta",
                ctx,
                *stt,
            )
            self.assertEqual(r_rag["ui_view"], "advisory")
            self.assertEqual(r_rag["ui_card"]["badge"], "UNVERIFIED SYMPTOM")
            self.assertIn("1800-180-1551", r_rag["ui_card"]["data"]["helpline"])

        asyncio.run(run_resilience())

    def test_03_qa_audit_regressions(self):
        """Regression checks for NLU delete-expense phrases, calculation bounds, and financial validation."""
        from app.tools.registry import registry

        async def run_regressions():
            ctx = SessionContext()

            # 1. Delete item+expense phrases must route to delete_expense, never record_expenses_batch
            for phrase in ("Delete labor expense", "Delete urea expense", "உரம் செலவு நீக்கு"):
                nlu = SemanticRuleExtractor.parse(phrase, ctx)
                self.assertEqual(nlu.tool_name, "delete_expense", f"Misrouted '{phrase}' to {nlu.tool_name}")

            # 2. Calculations reject <= 0 acreage and unsupported crops instead of silently substituting paddy
            r_neg = await registry.execute("calculate_fertilizer", {"crop": "paddy", "acreage": -2.0}, language="en")
            self.assertFalse(r_neg.success)
            self.assertEqual(r_neg.status, "needs_clarification")

            r_unsup = await registry.execute("calculate_fertilizer", {"crop": "grapes", "acreage": 2.0}, language="en")
            self.assertFalse(r_unsup.success)
            self.assertEqual(r_unsup.status, "needs_clarification")

            # 3. Sales and financial writes reject <= 0 quantity, price, or amount
            r_bad_sale = await registry.execute(
                "record_sale",
                {"crop": "paddy", "quantity_value": 0, "unit_price": 2000},
                language="en",
            )
            self.assertFalse(r_bad_sale.success)
            self.assertEqual(r_bad_sale.status, "needs_clarification")

            r_bad_tx = await registry.execute(
                "record_financial_transaction",
                {"tx_type": "expense", "amount": -500},
                confirmed=True,
                language="en",
            )
            self.assertFalse(r_bad_tx.success)
            self.assertEqual(r_bad_tx.status, "needs_clarification")

        asyncio.run(run_regressions())

    def test_04_weather_today_is_not_misrouted_as_dashboard_date_filter(self):
        """A relative date inside a weather question belongs to weather, not dashboard navigation."""
        ctx = SessionContext()
        for phrase in (
            "What is the weather in Thanjavur for today?",
            "Madurai weather today",
            "இன்று தஞ்சாவூர் வானிலை எப்படி இருக்கு?",
        ):
            nlu = SemanticRuleExtractor.parse(phrase, ctx)
            self.assertEqual(nlu.tool_name, "get_weather", phrase)

    def test_05_explicit_multi_intent_runs_multiple_read_only_tools(self):
        """Strong sequencing phrases can run multiple deterministic tools in spoken order."""
        async def scenario():
            ctx = SessionContext()
            phrase = "Calculate fertilizer for 2 acres paddy and then estimate yield for 2 acres paddy"
            with patch.dict(os.environ, {"GEMINI_API_KEY": "", "OLLAMA_BASE_URL": ""}, clear=False):
                nlu = await extract_intent_with_llm(phrase, ctx)
                self.assertEqual(nlu.intent, "multi_intent")
                self.assertEqual(
                    [call["tool_name"] for call in nlu.tool_calls],
                    ["calculate_fertilizer", "calculate_yield_estimate"],
                )
                response = await execute_farmer_command(
                    phrase, "en", ctx, "faster-whisper", "Faster-Whisper"
                )
                self.assertEqual(len(response["tool_calls"]), 2)
                self.assertTrue(all(call["status"] == "success" for call in response["tool_calls"]))
                self.assertEqual(response["ui_view"], "advisory")

        asyncio.run(scenario())

    def test_06_asr_tanglish_crop_variants_remain_actionable(self):
        """Common phonetic STT spellings still resolve to the intended crop."""
        parsed = SemanticRuleExtractor.parse(
            "nella uq urea fertilizer evlo venum for 2 acres",
            SessionContext(),
        )
        self.assertEqual(parsed.tool_name, "calculate_fertilizer")
        self.assertEqual(parsed.arguments.get("crop"), "paddy")
        self.assertEqual(parsed.arguments.get("acreage"), 2.0)

    def test_07_real_conversation_phrases_preempt_broad_crop_and_memory_routes(self):
        """Production QA phrases must select their exact workflow deterministically."""
        cases = {
            "Log that I completed paddy weeding today": "log_farm_activity",
            "Show my recent farm activities": "get_farm_activities",
            "Show all my paddy expenses": "query_expenses",
            "Give me my farm financial summary for 30 days": "get_financial_summary",
            "Record 2000 rupees received from Kumar for the paddy sale": "record_sale_payment",
            "Show unpaid and partially paid paddy sales": "query_sales_revenue",
            "Give source-grounded advice for paddy leaf blast in Thanjavur at vegetative stage": "get_crop_advisory",
            "Analyze profit and break-even for my paddy farm": "analyze_farm_profit",
            "I spent 120 rupees on urea and 80 rupees on farm labor for paddy today": "record_expenses_batch",
        }
        ctx = SessionContext(last_crop="paddy", last_district="Thanjavur")
        for phrase, expected in cases.items():
            parsed = SemanticRuleExtractor.parse(phrase, ctx.model_copy(deep=True))
            self.assertEqual(parsed.tool_name, expected, phrase)

    def test_08_hindi_language_is_preserved_for_tool_responses(self):
        async def scenario():
            response = await execute_farmer_command(
                "थंजावुर का मौसम बताओ", "hi", SessionContext(), "gemini", "Gemini Audio"
            )
            self.assertEqual(response["language"], "hi")

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
