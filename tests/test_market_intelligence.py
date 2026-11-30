import sys
import os
import csv
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath("backend"))

from app import db
from app.tools.market_data import normalize_price_units, load_attributed_snapshot
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor


class TestAgmarknetMarketIntelligence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def test_01_price_unit_normalization_quintal_kg_ton(self):
        """Prices normalize cleanly between Quintal (100kg), Kilogram (1kg), and Ton (1000kg)."""
        # Quintal input -> Kg & Quintal output
        norm_qtl = normalize_price_units(2800, 4200, 3500, raw_unit="Quintal")
        self.assertEqual(norm_qtl["per_quintal"]["modal"], 3500)
        self.assertEqual(norm_qtl["per_kg"]["modal"], 35)
        self.assertEqual(norm_qtl["per_kg"]["min"], 28)
        self.assertEqual(norm_qtl["per_kg"]["max"], 42)

        # Kg input -> Quintal & Kg output
        norm_kg = normalize_price_units(45, 65, 55, raw_unit="Kg")
        self.assertEqual(norm_kg["per_kg"]["modal"], 55)
        self.assertEqual(norm_kg["per_quintal"]["modal"], 5500)

        # Ton input -> Quintal & Kg output
        norm_ton = normalize_price_units(30000, 34000, 32000, raw_unit="Ton")
        self.assertEqual(norm_ton["per_quintal"]["modal"], 3200)
        self.assertEqual(norm_ton["per_kg"]["modal"], 32)

    def test_02_zero_config_key_not_set_and_attributed_snapshot(self):
        """When DATA_GOV_API_KEY is unset, gracefully announces 'Key not set' and uses dated snapshot."""
        async def run_test():
            with patch.dict(os.environ, {"DATA_GOV_API_KEY": ""}):
                res = await registry.execute("get_market_prices", {"crop": "tomato"}, language="ta")
                self.assertEqual(res.status, "success")
                card = res.ui_card
                data = card["data"]

                self.assertFalse(data["is_live"])
                self.assertEqual(data["api_key_status"], "Key not set")
                self.assertIn("KEY NOT SET", card["badge"])
                self.assertIn("Key not set", res.spoken_text_ta)
                self.assertIn("api key not set", res.spoken_text_en.lower())
                self.assertEqual(data["dataset_date"], "2026-11-28")
                self.assertIn("data.gov.in", data["source_url"])
                self.assertGreaterEqual(len(data["comparison_rows"]), 3)
                # Ensure normalized quintal & kg values are present
                self.assertIn("per_quintal", data)
                self.assertIn("per_kg", data)
                self.assertEqual(data["per_quintal"]["modal"], data["per_kg"]["modal"] * 100)

        asyncio.run(run_test())

    def test_03_spoken_crop_district_and_market_queries(self):
        """Spoken Tamil/English queries for crop, district, and mandi resolve and return comparison tables."""
        async def run_test():
            ctx = SessionContext()

            # Query 1: Market + Crop in Tamil
            nlu1 = SemanticRuleExtractor.parse("ஒட்டன்சத்திரம் தக்காளி விலை என்ன?", ctx)
            self.assertEqual(nlu1.tool_name, "get_market_prices")
            self.assertEqual(nlu1.arguments.get("crop"), "tomato")
            self.assertEqual(nlu1.arguments.get("market"), "Oddanchatram")
            self.assertEqual(nlu1.arguments.get("district"), "Dindigul")

            res1 = await registry.execute(nlu1.tool_name, nlu1.arguments, language="ta")
            self.assertEqual(res1.status, "success")
            d1 = res1.ui_card["data"]
            self.assertIn("Oddanchatram", d1["mandi"])
            self.assertIn("variety", d1)
            self.assertIn("arrival_date", d1)
            self.assertGreater(len(d1["comparison_rows"]), 1)

            # Query 2: District only ("திண்டுக்கல் சந்தை விலை என்ன?") with clean session context
            ctx2 = SessionContext()
            nlu2 = SemanticRuleExtractor.parse("திண்டுக்கல் சந்தை விலை என்ன?", ctx2)
            self.assertEqual(nlu2.arguments.get("district"), "Dindigul")
            res2 = await registry.execute(nlu2.tool_name, nlu2.arguments, language="ta")
            self.assertEqual(res2.status, "success")
            self.assertEqual(res2.ui_card["data"]["district"], "Dindigul")

        asyncio.run(run_test())

    def test_04_live_data_gov_api_and_sqlite_caching(self):
        """When DATA_GOV_API_KEY is set, queries data.gov.in API, normalizes records, and caches to SQLite."""
        mock_payload = {
            "records": [
                {
                    "state": "Tamil Nadu",
                    "district": "Erode",
                    "market": "Erode",
                    "commodity": "Turmeric",
                    "variety": "Finger",
                    "grade": "FAQ",
                    "arrival_date": "30/11/2026",
                    "min_price": "14200",
                    "max_price": "16500",
                    "modal_price": "15400",
                },
                {
                    "state": "Tamil Nadu",
                    "district": "Salem",
                    "market": "Salem",
                    "commodity": "Turmeric",
                    "variety": "Bulb",
                    "grade": "FAQ",
                    "arrival_date": "30/11/2026",
                    "min_price": "12500",
                    "max_price": "14100",
                    "modal_price": "13300",
                },
            ]
        }

        async def run_test():
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = mock_payload

            with patch.dict(os.environ, {"DATA_GOV_API_KEY": "test_valid_key_placeholder"}):
                with patch("httpx.AsyncClient.get", return_value=mock_resp) as mock_get:
                    res = await registry.execute("get_market_prices", {"crop": "turmeric", "district": "Erode"}, language="ta")
                    self.assertTrue(mock_get.called)
                    self.assertEqual(res.status, "success")
                    data = res.ui_card["data"]
                    self.assertTrue(data["is_live"])
                    self.assertEqual(data["api_key_status"], "configured")
                    self.assertEqual(data["per_quintal"]["modal"], 15400)
                    self.assertEqual(data["per_kg"]["modal"], 154)
                    self.assertEqual(data["variety"], "Finger")
                    self.assertEqual(data["arrival_date"], "30/11/2026")
                    self.assertEqual(len(data["comparison_rows"]), 2)
                    self.assertIn("AGMARKNET LIVE", res.ui_card["badge"])

        asyncio.run(run_test())

    def test_05_attributed_csv_loading_and_no_fictional_prices(self):
        """Supports downloaded data.gov.in CSV files and never generates fictional prices for missing crops."""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "mandi_download.csv"
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["State", "District", "Market", "Commodity", "Variety", "Grade", "Arrival_Date", "Min_Price", "Max_Price", "Modal_Price"],
                )
                writer.writeheader()
                writer.writerow({
                    "State": "Tamil Nadu",
                    "District": "Madurai",
                    "Market": "Melur",
                    "Commodity": "Jasmine",
                    "Variety": "Madurai Malli",
                    "Grade": "FAQ",
                    "Arrival_Date": "29/11/2026",
                    "Min_Price": "40000",
                    "Max_Price": "60000",
                    "Modal_Price": "50000",
                })

            loaded = load_attributed_snapshot(csv_path)
            self.assertEqual(loaded["metadata"]["dataset_date"], "29/11/2026")
            self.assertEqual(len(loaded["records"]), 1)

        # Ensure unknown crop does not invent fictional prices
        async def run_no_match():
            with patch.dict(os.environ, {"DATA_GOV_API_KEY": ""}):
                res = await registry.execute("get_market_prices", {"crop": "saffron_exotic"}, language="en")
                self.assertEqual(res.status, "success")
                self.assertEqual(res.ui_card["data"]["modal_price"], 0)
                self.assertIn("NO MATCH", res.ui_card["badge"])

        asyncio.run(run_no_match())


if __name__ == "__main__":
    unittest.main()
