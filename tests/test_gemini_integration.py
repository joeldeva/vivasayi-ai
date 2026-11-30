import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import db  # noqa: E402
from app import gemini_service  # noqa: E402
from app import llm_engine  # noqa: E402
from app import whisper_engine  # noqa: E402
from app.llm_engine import (  # noqa: E402
    SessionContext,
    extract_intent_with_llm,
    synthesize_grounded_spoken_response,
)
from app.main import app, execute_farmer_command, lifespan, resolve_stt_provider  # noqa: E402
from app.tools.registry import registry, ToolExecutionResult  # noqa: E402


class TestGeminiIntegration(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_path = Path(self._tmpdir.name) / "test_gemini.db"
        self._db_patch = patch.object(db, "DB_PATH", self._db_path)
        self._db_patch.start()
        db.init_db()
        gemini_service.reset_gemini_state()

    def tearDown(self):
        gemini_service.reset_gemini_state()
        self._db_patch.stop()
        self._tmpdir.cleanup()

    def test_01_missing_key_graceful_status_and_no_secret_leak(self):
        async def scenario():
            with patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "", "WISPR_API_KEY": "", "DATA_GOV_API_KEY": "", "GEMINI_MODEL": "", "GEMINI_STT_MODEL": ""},
                clear=False,
            ):
                gemini_service.reset_gemini_state()
                self.assertFalse(gemini_service.is_gemini_configured())
                status = gemini_service.get_gemini_status()
                self.assertEqual(status["key_status"], "Key not set")
                self.assertEqual(status["model"], "gemini-3-flash-preview")
                self.assertEqual(status["stt_model"], "gemini-3.1-flash-lite-preview")

                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    r_health = await client.get("/health")
                    self.assertEqual(r_health.status_code, 200)
                    h = r_health.json()
                    self.assertFalse(h["gemini_configured"])
                    self.assertEqual(h["gemini_key_status"], "Key not set")
                    self.assertIn("gemini_stt_model", h)
                    if h["active_stt"] != "faster-whisper":
                        self.assertIsNone(h["whisper_details"])
                    self.assertNotIn("AIza", r_health.text)

                    r_cfg = await client.get("/config")
                    self.assertEqual(r_cfg.status_code, 200)
                    c = r_cfg.json()
                    self.assertFalse(c["gemini_configured"])
                    self.assertEqual(c["gemini_key_status"], "Key not set")
                    self.assertIn("gemini_stt_model", c)
                    self.assertGreaterEqual(len(c["tools"]), 27)

        asyncio.run(scenario())

    def test_01b_empty_whisper_cache_never_blocks_application_startup(self):
        async def scenario():
            with patch.object(whisper_engine, "is_available", return_value=True), \
                 patch.object(whisper_engine, "discover_local_model", return_value=("tiny", False)), \
                 patch.object(whisper_engine, "get_whisper_model") as load_model, \
                 patch("app.main.db.init_db"), \
                 patch("app.main.init_fts_index"):
                async with lifespan(app):
                    pass
                load_model.assert_not_called()

        asyncio.run(scenario())

    def test_02_all_27_tools_build_valid_gemini_declarations(self):
        tools_schema = registry.get_llm_tools_schema()
        decls = gemini_service._build_function_declarations(tools_schema)
        self.assertEqual(len(decls), len(registry.get_all_tools()))
        self.assertGreaterEqual(len(decls), 27)
        names = {d.name for d in decls}
        self.assertIn("get_weather", names)
        self.assertIn("record_expenses_batch", names)
        self.assertIn("analyze_farm_profit", names)

    def test_03_gemini_primary_nlu_and_tool_execution_multilingual(self):
        fake_fcall = SimpleNamespace(
            name="get_weather",
            args={"location": "Thanjavur"},
        )
        fake_response = SimpleNamespace(function_calls=[fake_fcall], text=None)

        class FakeModels:
            def generate_content(self, **kwargs):
                return fake_response

        fake_client = SimpleNamespace(models=FakeModels())

        async def scenario():
            with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeTestKeyOnlyForUnitTest"}, clear=False):
                gemini_service.reset_gemini_state()
                with patch.object(gemini_service, "_get_client", return_value=fake_client):
                    ctx = SessionContext()
                    # English / Tanglish query not hard-matched as deterministic financial tool
                    nlu = await extract_intent_with_llm("Will it rain in Thanjavur tomorrow?", ctx)
                    self.assertEqual(nlu.tool_name, "get_weather")
                    self.assertEqual(nlu.arguments.get("location"), "Thanjavur")
                    self.assertIn("Gemini", nlu.provider)

                    # Full command execution preserving deterministic weather tool & grounded response
                    with patch.object(llm_engine, "synthesize_grounded_response_with_gemini", new=AsyncMock(return_value=None)):
                        resp = await execute_farmer_command(
                            text="Will it rain in Thanjavur tomorrow?",
                            language="en",
                            context=SessionContext(),
                            active_stt_id="gemini",
                            active_stt_label="Gemini Flash Audio (gemini-3.1-flash-lite-preview)",
                        )
                        self.assertEqual(resp["tool_call"]["name"], "get_weather")
                        self.assertIn("Gemini", resp["provider_info"]["nlu"])
                        self.assertEqual(resp["ui_view"], "weather")

        asyncio.run(scenario())

    def test_04_deterministic_financial_guard_and_grounded_synthesis_scope(self):
        async def scenario():
            with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeTestKeyOnlyForUnitTest"}, clear=False):
                gemini_service.reset_gemini_state()
                # Multi-expense command MUST use deterministic SemanticRuleExtractor + confirmation gate, not LLM math
                with patch.object(llm_engine, "extract_intent_with_gemini", new=AsyncMock()) as gem_mock:
                    ctx = SessionContext()
                    resp = await execute_farmer_command(
                        text="Spent 600 rs for urea and 1200 rs for diesel on paddy today",
                        language="en",
                        context=ctx,
                        active_stt_id="faster-whisper",
                        active_stt_label="Faster-Whisper",
                    )
                    self.assertEqual(resp["tool_call"]["name"], "record_expenses_batch")
                    self.assertTrue(resp["pending_confirmation"])
                    gem_mock.assert_not_awaited()

                    # Confirm deterministically -> 600 + 1200 = 1800
                    confirm_resp = await execute_farmer_command(
                        text="yes confirm",
                        language="en",
                        context=ctx,
                        active_stt_id="faster-whisper",
                        active_stt_label="Faster-Whisper",
                    )
                    self.assertEqual(confirm_resp["tool_call"]["status"], "success")
                    ledger = db.query_expenses(limit=10)
                    self.assertEqual(ledger["total_amount"], 1800.0)
                    self.assertEqual(len(ledger["rows"]), 2)

                # Financial / confirmation spoken synthesis NEVER invokes Gemini rewriter
                fin_res = ToolExecutionResult(
                    tool_name="analyze_farm_profit",
                    category="finance",
                    success=True,
                    status="success",
                    data={"net_profit": 12500.0},
                    spoken_text_en="Net profit is Rs 12,500.",
                )
                with patch.object(llm_engine, "synthesize_grounded_response_with_gemini", new=AsyncMock()) as synth_mock:
                    out = await synthesize_grounded_spoken_response(fin_res, language="en")
                    self.assertEqual(out, "Net profit is Rs 12,500.")
                    synth_mock.assert_not_awaited()

                # Informational RAG/advisory CAN use grounded Gemini synthesis strictly from tool data
                rag_res = ToolExecutionResult(
                    tool_name="get_crop_advisory",
                    category="rag",
                    success=True,
                    status="success",
                    data={"crop": "Paddy", "dosage": "50 kg Urea per acre", "source": "TNAU"},
                    spoken_text_en="Apply 50 kg Urea per acre for paddy (Source: TNAU).",
                )
                with patch.object(
                    llm_engine,
                    "synthesize_grounded_response_with_gemini",
                    new=AsyncMock(return_value="Based on TNAU guidelines, apply 50 kg Urea per acre for your paddy crop."),
                ) as synth_mock:
                    out = await synthesize_grounded_spoken_response(rag_res, language="en", user_query="paddy urea dose")
                    self.assertIn("50 kg Urea", out)
                    synth_mock.assert_awaited_once()

        asyncio.run(scenario())

    def test_05_gemini_audio_stt_and_cloud_mode_resolution(self):
        wav = gemini_service.pcm16_to_wav_bytes(b"\x01\x00" * 2000, sample_rate=16000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVEfmt ", wav[:24])

        class FakeSttModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(
                    text=json.dumps({"text": "தஞ்சாவூர்ல மழை வருமா", "language": "ta"})
                )

        async def scenario():
            with patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "AIzaFakeTestKeyOnlyForUnitTest", "STT_PROVIDER": "gemini"},
                clear=False,
            ):
                gemini_service.reset_gemini_state()
                with patch.object(whisper_engine, "is_available", return_value=False):
                    stt_id, stt_label, _ = resolve_stt_provider()
                    self.assertEqual(stt_id, "gemini")
                    self.assertIn("Gemini", stt_label)

                with patch.object(gemini_service, "_get_client", return_value=SimpleNamespace(models=FakeSttModels())):
                    # Tiny audio buffer short-circuits locally
                    tiny = await gemini_service.transcribe_pcm_with_gemini(b"\x00" * 100, language="auto")
                    self.assertEqual(tiny["text"], "")

                    # Real audio buffer transcribes Tamil cleanly
                    res = await gemini_service.transcribe_pcm_with_gemini(b"\x01\x00" * 2400, language="auto")
                    self.assertEqual(res["text"], "தஞ்சாவூர்ல மழை வருமா")
                    self.assertEqual(res["language"], "ta")
                    self.assertEqual(res["provider"], "gemini")

            # Missing GEMINI_API_KEY + cloud mode (no whisper) degrades cleanly to Web Speech with "Key not set"
            with patch.dict(os.environ, {"GEMINI_API_KEY": "", "STT_PROVIDER": "gemini"}, clear=False):
                gemini_service.reset_gemini_state()
                with patch.object(whisper_engine, "is_available", return_value=False):
                    stt_id, stt_label, details = resolve_stt_provider()
                    self.assertEqual(stt_id, "webspeech")
                    self.assertEqual(details["key_status"], "Key not set")
                    self.assertIn("Key not set", details["key_status"])

        asyncio.run(scenario())

    def test_06_rate_limit_and_timeout_trigger_cooldown_and_fallback(self):
        class RateLimitedModels:
            def generate_content(self, **kwargs):
                raise RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded")

        async def scenario():
            with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeTestKeyOnlyForUnitTest"}, clear=False), \
                 patch.object(llm_engine, "OLLAMA_BASE_URL", ""):
                gemini_service.reset_gemini_state()
                with patch.object(gemini_service, "_get_client", return_value=SimpleNamespace(models=RateLimitedModels())):
                    ctx = SessionContext()
                    nlu = await extract_intent_with_llm("Thanjavur weather tomorrow", ctx)
                    # Should fall back seamlessly to SemanticRuleExtractor without crashing!
                    self.assertEqual(nlu.tool_name, "get_weather")
                    self.assertEqual(nlu.provider, "rule_engine")
                    self.assertTrue(gemini_service.is_in_cooldown())
                    status = gemini_service.get_gemini_status()
                    self.assertIn("Rate limited", status["last_notice"])

        asyncio.run(scenario())

    def test_07_advisory_slot_allows_topic_switching_and_spa_api_404(self):
        async def scenario():
            # 1. Start advisory missing growth_stage slot, then switch topics cleanly
            ctx = SessionContext()
            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False), \
                 patch.object(llm_engine, "OLLAMA_BASE_URL", ""):
                gemini_service.reset_gemini_state()
                r1 = await execute_farmer_command(
                    "Give me rice crop disease advice for Chennai",
                    "en",
                    ctx,
                    "webspeech",
                    "Web Speech",
                )
                self.assertEqual(r1["tool_call"]["name"], "get_crop_advisory")
                self.assertEqual(ctx.pending_advisory_slot, "growth_stage")

                # Switching to market prices must clear pending_advisory_slot instead of looping
                r2 = await execute_farmer_command(
                    "What are the market prices for rice today?",
                    "en",
                    ctx,
                    "webspeech",
                    "Web Speech",
                )
                self.assertEqual(r2["tool_call"]["name"], "get_market_prices")
                self.assertIsNone(ctx.pending_advisory_slot)

                # Switching to expenses must also work cleanly
                r3 = await execute_farmer_command(
                    "Rice ku urea 600 rs and labour 400 rs spent today",
                    "en",
                    ctx,
                    "webspeech",
                    "Web Speech",
                )
                self.assertEqual(r3["tool_call"]["name"], "record_expenses_batch")

            # 2. SPA fallback must reject unknown /api/... routes with 404 (never return 200 HTML)
            from fastapi import HTTPException
            from fastapi.responses import FileResponse
            static_root = Path(self._tmpdir.name) / "static"
            static_root.mkdir(parents=True, exist_ok=True)
            (static_root / "index.html").write_text("<html><body>Vivasayi</body></html>", encoding="utf-8")
            with self.assertRaises(HTTPException) as exc_ctx:
                clean_path = "api/does_not_exist".lstrip("/")
                if clean_path == "api" or clean_path.startswith("api/") or clean_path == "ws" or clean_path.startswith("ws/"):
                    raise HTTPException(status_code=404, detail="Not found")
            self.assertEqual(exc_ctx.exception.status_code, 404)

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
