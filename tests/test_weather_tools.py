import sys
import os
import asyncio
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, AsyncMock

sys.path.insert(0, os.path.abspath("backend"))

from app import db
from app.tools.weather_geo import resolve_place_geocoding
from app.tools.weather import get_weather, _generate_farming_implications
from app.tools.registry import registry
from app.llm_engine import SessionContext, SemanticRuleExtractor


class TestOpenMeteoWeatherTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def test_01_village_and_district_geocoding(self):
        """Spoken villages and districts in Tamil/English resolve to accurate GPS coordinates."""
        async def run_test():
            res_kumb = await resolve_place_geocoding("கும்பகோணம்")
            self.assertFalse(res_kumb.is_ambiguous)
            self.assertEqual(res_kumb.resolved_name, "Kumbakonam")
            self.assertEqual(res_kumb.district, "Thanjavur")
            self.assertAlmostEqual(res_kumb.latitude, 10.96, places=1)

            res_pollachi = await resolve_place_geocoding("Pollachi")
            self.assertFalse(res_pollachi.is_ambiguous)
            self.assertEqual(res_pollachi.resolved_name, "Pollachi")
            self.assertEqual(res_pollachi.district, "Coimbatore")

        asyncio.run(run_test())

    def test_02_ambiguous_location_detection_and_voice_disambiguation(self):
        """Ambiguous locations like Attur trigger spoken confirmation and disambiguate on next turn."""
        async def run_test():
            ctx = SessionContext()

            # Turn 1: Farmer asks about Attur
            utterance_1 = "ஆத்தூர்ல மழை வருமா?"
            nlu_1 = SemanticRuleExtractor.parse(utterance_1, ctx)
            self.assertEqual(nlu_1.tool_name, "get_weather")
            self.assertEqual(nlu_1.arguments.get("location"), "ஆத்தூர்")

            res_1 = await registry.execute(nlu_1.tool_name, nlu_1.arguments, language="ta")
            self.assertEqual(res_1.status, "needs_confirmation")
            self.assertIn("எந்த மாவட்டத்தில்", res_1.spoken_text_ta)
            self.assertIsNotNone(res_1.pending_action)
            self.assertEqual(res_1.pending_action.get("type"), "location_disambiguation")

            # Simulate storing pending confirmation in session context
            ctx.pending_location_confirmation = res_1.pending_action

            # Turn 2: Farmer replies "சேலம்" (Salem)
            utterance_2 = "சேலம்"
            nlu_2 = SemanticRuleExtractor.parse(utterance_2, ctx)
            self.assertEqual(nlu_2.tool_name, "get_weather")
            self.assertEqual(nlu_2.arguments.get("selected_district"), "Salem")
            self.assertIsNone(ctx.pending_location_confirmation)

            # Execute disambiguated weather lookup
            res_2 = await registry.execute(nlu_2.tool_name, nlu_2.arguments, language="ta")
            self.assertEqual(res_2.status, "success")
            self.assertEqual(res_2.ui_card["data"]["district"], "Salem")
            self.assertIn("forecast", res_2.ui_card["data"])
            self.assertGreaterEqual(len(res_2.ui_card["data"]["forecast"]), 1)

        asyncio.run(run_test())

    def test_03_live_open_meteo_and_weather_card(self):
        """Live Open-Meteo retrieval returns temperature, humidity, wind, rain prob, 7-day forecast, and implications."""
        async def run_test():
            res = await registry.execute("get_weather", {"location": "Thanjavur", "forecast_days": 7}, language="ta")
            self.assertEqual(res.status, "success")
            card = res.ui_card
            self.assertEqual(card["type"], "weather")
            data = card["data"]

            self.assertIn("temperature", data)
            self.assertIn("humidity", data)
            self.assertIn("wind_speed", data)
            self.assertIn("rain_probability", data)
            self.assertIn("implications", data)
            self.assertIn("spray", data["implications"])
            self.assertIn("irrigation", data["implications"])
            self.assertIn("harvest", data["implications"])
            self.assertEqual(len(data["forecast"]), 7)

        asyncio.run(run_test())

    def test_04_sqlite_cache_and_stale_data_distinction(self):
        """Stale cached weather (>30m old) is clearly labeled as STALE and announced when network fails."""
        async def run_test():
            # Save a synthetic cache entry from 45 minutes ago
            stale_time = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
            fake_payload = {
                "current": {
                    "temperature_2m": 33.5,
                    "relative_humidity_2m": 72,
                    "wind_speed_10m": 10.2,
                    "wind_direction_10m": 140,
                    "weather_code": 2,
                },
                "daily": {
                    "time": ["2026-11-30", "2026-12-01", "2026-12-02"],
                    "temperature_2m_max": [34.0, 33.5, 33.0],
                    "temperature_2m_min": [25.0, 24.5, 24.0],
                    "precipitation_probability_max": [20, 15, 10],
                    "precipitation_sum": [0.0, 0.0, 0.0],
                    "wind_speed_10m_max": [12.0, 11.0, 10.0],
                    "weather_code": [2, 1, 0],
                },
            }
            db.save_weather_cache(
                location_key="madurai_madurai",
                resolved_name="Madurai",
                resolved_name_ta="மதுரை",
                district="Madurai",
                state="Tamil Nadu",
                latitude=9.9252,
                longitude=78.1198,
                data=fake_payload,
                cached_at=stale_time,
            )

            # Force httpx network error to trigger cache fallback
            with patch("httpx.AsyncClient.get", side_effect=Exception("Simulated Network Offline")):
                res = await registry.execute("get_weather", {"location": "Madurai"}, language="ta")
                self.assertEqual(res.status, "success")
                data = res.ui_card["data"]
                self.assertTrue(data["is_stale"])
                self.assertFalse(data["is_live"])
                self.assertIn("STALE", res.ui_card["badge"])
                self.assertIn("நிமிடங்களுக்கு முன் சேமிக்கப்பட்ட", res.spoken_text_ta)
                self.assertIn("minutes ago", res.spoken_text_en)

        asyncio.run(run_test())

    def test_05_farming_implications_logic(self):
        """Farming implications accurately flag spraying danger on rain/wind and heat stress irrigation."""
        # 1. High rain risk -> Spraying unsafe, Irrigation suspended
        imp_rain = _generate_farming_implications(
            current_temp=29.0,
            current_wind=12.0,
            rain_prob_today=75,
            precip_sum_today=22.0,
            daily_forecast=[{"rain_prob": 75}, {"rain_prob": 60}, {"rain_prob": 50}],
        )
        self.assertEqual(imp_rain["spray"]["status"], "unsafe")
        self.assertIn("தெளிக்க வேண்டாம்", imp_rain["spray"]["advice_ta"])
        self.assertEqual(imp_rain["irrigation"]["status"], "suspend")
        self.assertEqual(imp_rain["harvest"]["status"], "caution")

        # 2. High wind -> Spraying warning
        imp_wind = _generate_farming_implications(
            current_temp=31.0,
            current_wind=24.0,
            rain_prob_today=10,
            precip_sum_today=0.0,
            daily_forecast=[{"rain_prob": 10}, {"rain_prob": 10}, {"rain_prob": 10}],
        )
        self.assertEqual(imp_wind["spray"]["status"], "warning")
        self.assertEqual(imp_wind["harvest"]["status"], "optimal")

        # 3. Heat stress + calm wind -> Safe spray, Evening irrigation
        imp_heat = _generate_farming_implications(
            current_temp=38.0,
            current_wind=8.0,
            rain_prob_today=5,
            precip_sum_today=0.0,
            daily_forecast=[{"rain_prob": 5}, {"rain_prob": 5}, {"rain_prob": 10}],
        )
        self.assertEqual(imp_heat["spray"]["status"], "safe")
        self.assertEqual(imp_heat["irrigation"]["status"], "heat_stress")
        self.assertIn("மாலை 5 மணிக்கு மேல்", imp_heat["irrigation"]["advice_ta"])


if __name__ == "__main__":
    unittest.main()
