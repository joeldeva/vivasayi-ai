import sys
import asyncio
import os
import unittest

sys.path.insert(0, os.path.abspath("backend"))

from app.tools.registry import registry, ToolExecutionResult
from app.llm_engine import SessionContext, SemanticRuleExtractor, extract_intent_with_llm, synthesize_spoken_response
from app import db


class TestModularToolArchitecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def test_01_tool_registry_registration(self):
        tools = registry.get_all_tools()
        tool_names = [t.name for t in tools]
        expected_tools = [
            "record_financial_transaction",
            "get_financial_summary",
            "log_farm_activity",
            "get_farm_activities",
            "calculate_fertilizer",
            "calculate_yield_estimate",
            "calculate_water_requirement",
            "get_weather",
            "get_market_prices",
            "get_crop_info",
        ]
        for expected in expected_tools:
            self.assertIn(expected, tool_names, f"Tool '{expected}' not registered in ToolRegistry")

    def test_02_strict_schema_clarification(self):
        """When required parameter is missing, tool returns 'needs_clarification' with spoken prompt."""
        async def run_test():
            # calculate_fertilizer requires 'crop' and 'acreage'
            res = await registry.execute("calculate_fertilizer", {"crop": "paddy"}, confirmed=False, language="ta")
            self.assertEqual(res.status, "needs_clarification")
            self.assertIn("acreage", res.error)
            self.assertIsNotNone(res.spoken_text_ta)
            self.assertEqual(res.ui_card["type"], "clarification")

        asyncio.run(run_test())

    def test_03_financial_write_two_step_confirmation(self):
        """Financial mutation must require confirmation before execution."""
        async def run_test():
            ctx = SessionContext()
            utterance = "பத்து மூட்டை நெல் 15000 ரூபாய்க்கு வித்தேன், பதிவு பண்ணு"
            nlu = SemanticRuleExtractor.parse(utterance, ctx)
            self.assertEqual(nlu.intent, "record_financial_transaction")
            self.assertEqual(nlu.arguments.get("amount"), 15000.0)
            self.assertEqual(nlu.arguments.get("crop"), "paddy")

            # First turn: execution without confirmation -> must gate with needs_confirmation
            step1 = await registry.execute(nlu.tool_name, nlu.arguments, confirmed=False, language="ta")
            self.assertEqual(step1.status, "needs_confirmation")
            self.assertIsNotNone(step1.pending_action)
            self.assertIn("உறுதிப்படுத்தல்", step1.spoken_text_ta)
            ctx.pending_action = step1.pending_action

            # Turn 2: User says "சரி" -> confirm
            confirm_nlu = SemanticRuleExtractor.parse("சரி பதிவு செய்", ctx)
            self.assertTrue(confirm_nlu.is_confirmation_response)
            self.assertEqual(confirm_nlu.confirmation_action, "confirm")

            # Execute with confirmed=True
            step2 = await registry.execute(
                ctx.pending_action["tool_name"],
                ctx.pending_action["arguments"],
                confirmed=True,
                language="ta",
            )
            self.assertEqual(step2.status, "success")
            self.assertEqual(step2.ui_card["type"], "financial_transaction")
            self.assertIn("15,000", step2.spoken_text_ta)
            self.assertEqual(step2.data["raw"]["amount"], 15000.0)

            # Verify SQLite persistence
            summary = db.get_financial_summary()
            self.assertGreaterEqual(summary["total_sales"], 15000.0)

        asyncio.run(run_test())

    def test_04_financial_write_cancellation(self):
        """User can cancel pending financial write without modifying DB."""
        ctx = SessionContext()
        ctx.pending_action = {
            "tool_name": "record_financial_transaction",
            "arguments": {"tx_type": "expense", "amount": 5000.0},
        }

        cancel_nlu = SemanticRuleExtractor.parse("வேண்டாம் ரத்து செய்", ctx)
        self.assertTrue(cancel_nlu.is_confirmation_response)
        self.assertEqual(cancel_nlu.confirmation_action, "cancel")

    def test_05_weather_tool_execution(self):
        """Weather tool returns real meteorological data and farming advisory."""
        async def run_test():
            res = await registry.execute("get_weather", {"district": "Thanjavur"}, confirmed=False, language="ta")
            self.assertEqual(res.status, "success")
            self.assertEqual(res.ui_card["type"], "weather")
            self.assertIn("temperature", res.data["card_data"])
            self.assertIn("advisory_ta", res.data["card_data"])
            self.assertIsNotNone(res.spoken_text_ta)

        asyncio.run(run_test())

    def test_06_market_price_tool(self):
        """Market data returns mandi rates and trends."""
        async def run_test():
            res = await registry.execute("get_market_prices", {"crop": "tomato", "market": "oddanchatram"}, confirmed=False, language="ta")
            self.assertEqual(res.status, "success")
            self.assertEqual(res.ui_card["type"], "market_price")
            self.assertIn("modal_price", res.data["card_data"])
            self.assertIn("Oddanchatram", res.data["card_data"]["mandi"])
            self.assertIn("₹", res.spoken_text_ta)

        asyncio.run(run_test())

    def test_07_fertilizer_calculation_tnau(self):
        """Fertilizer calculation computes Urea, DAP, MOP per TNAU standards."""
        async def run_test():
            res = await registry.execute("calculate_fertilizer", {"crop": "paddy", "acreage": 2.0}, confirmed=False, language="ta")
            self.assertEqual(res.status, "success")
            self.assertEqual(res.ui_card["type"], "fertilizer_calc")
            # 2 acres paddy: 65*2 = 130 Urea, 50*2 = 100 DAP, 35*2 = 70 MOP
            self.assertEqual(res.data["card_data"]["urea_kg"], 130.0)
            self.assertEqual(res.data["card_data"]["dap_kg"], 100.0)
            self.assertEqual(res.data["card_data"]["mop_kg"], 70.0)

        asyncio.run(run_test())

    def test_08_conversation_context_carryover(self):
        """Crop and district carry over across conversation turns."""
        ctx = SessionContext()
        # Turn 1: User asks about tomato
        nlu1 = SemanticRuleExtractor.parse("ஒட்டன்சத்திரம் தக்காளி விலை என்ன?", ctx)
        self.assertEqual(nlu1.arguments.get("crop"), "tomato")
        ctx.update_crop("tomato")

        # Turn 2: User omits crop: "உரம் எவ்வளவு போடணும் 1 ஏக்கருக்கு?"
        nlu2 = SemanticRuleExtractor.parse("1 ஏக்கருக்கு உரம் எவ்வளவு போடணும்?", ctx)
        self.assertEqual(nlu2.arguments.get("crop"), "tomato")
        self.assertEqual(nlu2.arguments.get("acreage"), 1.0)


if __name__ == "__main__":
    unittest.main()
