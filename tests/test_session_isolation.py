import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx


ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import db  # noqa: E402
from app.main import app  # noqa: E402


class TestFarmerSessionIsolation(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_patch = patch.object(db, "DB_PATH", Path(self._tmpdir.name) / "vivasayi.db")
        self._db_patch.start()
        db.init_db()

    def tearDown(self):
        self._db_patch.stop()
        self._tmpdir.cleanup()

    def test_independent_sessions_use_distinct_persistent_ledgers(self):
        session_a = "farmer_session_a_1234567890"
        session_b = "farmer_session_b_1234567890"

        with db.session_scope(session_a):
            db.record_transaction("expense", 750, "fertilizer", crop="paddy", item="Urea")
            self.assertEqual(db.get_financial_summary()["total_expenses"], 750.0)

        with db.session_scope(session_b):
            self.assertEqual(db.get_financial_summary()["total_expenses"], 0.0)
            db.record_transaction("expense", 300, "labor", crop="tomato", item="Harvest labor")

        with db.session_scope(session_a):
            summary = db.get_financial_summary()
            self.assertEqual(summary["total_expenses"], 750.0)
            self.assertEqual(len(db.query_expenses()["rows"]), 1)

        with db.session_scope(session_b):
            summary = db.get_financial_summary()
            self.assertEqual(summary["total_expenses"], 300.0)
            self.assertEqual(len(db.query_expenses()["rows"]), 1)

        self.assertTrue((db.DB_PATH.parent / "sessions" / f"{session_a}.db").exists())
        self.assertTrue((db.DB_PATH.parent / "sessions" / f"{session_b}.db").exists())

    def test_private_http_reads_require_a_valid_session_header(self):
        async def scenario():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                missing = await client.get("/api/dashboard")
                self.assertEqual(missing.status_code, 400)

                invalid = await client.get(
                    "/api/dashboard",
                    headers={"X-Vivasayi-Session": "../other-farmer"},
                )
                self.assertEqual(invalid.status_code, 400)

                valid = await client.get(
                    "/api/dashboard",
                    headers={"X-Vivasayi-Session": "farmer_session_c_1234567890"},
                )
                self.assertEqual(valid.status_code, 200)
                self.assertIn("profit", valid.json())

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
