import os
import json
import asyncio
import base64
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Tuple, Dict, Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

from . import db
from . import whisper_engine
from . import gemini_service
from .rag import init_fts_index
from .tools.registry import registry, ToolExecutionResult
from .tools.dashboard_nav import build_dashboard_snapshot, resolve_view_for_tool, resolve_date_range, DASHBOARD_VIEWS
from .llm_engine import (
    SessionContext,
    extract_intent_with_llm,
    synthesize_spoken_response,
    synthesize_grounded_spoken_response,
    check_ollama_status,
    OLLAMA_MODEL,
)

# Load only the backend-local dotenv file.  Searching the current working
# directory made test runs silently consume credentials from the repository
# root and spend real provider quota. Docker Compose still loads root .env in
# configured runs, while zero-config and unit-test processes remain isolated.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("vivasayi")

WISPR_API_KEY = os.getenv("WISPR_API_KEY", "")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000").split(",")
CORS_ORIGIN_REGEX = os.getenv(
    "CORS_ORIGIN_REGEX",
    r"^https://[a-z0-9-]+\.(trycloudflare\.com|up\.railway\.app)$",
).strip()
STT_PROVIDER = os.getenv(
    "STT_PROVIDER",
    "faster-whisper" if whisper_engine.is_available() else ("gemini" if gemini_service.is_gemini_configured() else "wispr"),
)

WISPR_WS_URL = "wss://platform-api.wisprflow.ai/api/v1/dash/ws"
MAX_AUDIO_CHUNK_BYTES = int(os.getenv("MAX_AUDIO_CHUNK_BYTES", "65536"))
MAX_AUDIO_BUFFER_BYTES = int(os.getenv("MAX_AUDIO_BUFFER_BYTES", "960000"))
MAX_COMMAND_CHARS = int(os.getenv("MAX_COMMAND_CHARS", "2000"))


def is_allowed_websocket_origin(origin: Optional[str]) -> bool:
    """Apply the HTTP CORS allowlist to browser WebSocket handshakes.

    Non-browser/native clients normally omit Origin and remain supported.
    Browsers always send it, so an unexpected website cannot drive a farmer's
    open session or consume speech-provider quota.
    """
    if not origin:
        return True
    normalized = origin.rstrip("/")
    configured = {value.strip().rstrip("/") for value in CORS_ORIGINS if value.strip()}
    if "*" in configured or normalized in configured:
        return True
    if not CORS_ORIGIN_REGEX:
        return False
    try:
        return re.fullmatch(CORS_ORIGIN_REGEX, normalized) is not None
    except re.error:
        logger.error("Invalid CORS_ORIGIN_REGEX; rejecting non-allowlisted WebSocket origin")
        return False


def decode_audio_chunk(encoded: Any) -> bytes:
    """Strictly decode one bounded PCM chunk from an untrusted socket client."""
    if not isinstance(encoded, str) or not encoded:
        return b""
    # Base64 expands input by roughly 4/3; check before allocating the decode.
    max_encoded_chars = ((MAX_AUDIO_CHUNK_BYTES + 2) // 3) * 4
    if len(encoded) > max_encoded_chars:
        raise ValueError("Audio chunk is too large")
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("Audio chunk is not valid base64") from exc
    if len(decoded) > MAX_AUDIO_CHUNK_BYTES:
        raise ValueError("Audio chunk is too large")
    return decoded


def normalized_command_text(value: Any) -> str:
    """Validate voice-command text before intent parsing or tool execution."""
    if not isinstance(value, str):
        raise ValueError("Command text must be a string")
    text = value.strip()
    if len(text) > MAX_COMMAND_CHARS:
        raise ValueError("Command is too long")
    return text


def resolve_stt_provider() -> Tuple[str, str, Dict[str, Any]]:
    """
    Resolve the active STT provider cleanly across local and cloud modes:
    1. Wispr Flow: if explicitly requested and WISPR_API_KEY is configured.
    2. Gemini Flash Audio (Cloud): if STT_PROVIDER=gemini OR in cloud-only mode (no faster-whisper) with GEMINI_API_KEY.
    3. Faster-Whisper: local high-performance engine using discovered/cached models.
    4. Web Speech API: browser-native fallback.
    Never misrepresents fallback usage or crashes on missing keys.
    """
    requested = os.getenv("STT_PROVIDER", STT_PROVIDER).strip().lower()
    wispr_key = os.getenv("WISPR_API_KEY", WISPR_API_KEY).strip()

    if requested == "wispr" and wispr_key:
        return "wispr", "Wispr Flow (Cloud)", {"key_status": "configured"}

    if requested == "gemini":
        gem_status = gemini_service.get_gemini_status()
        if gem_status["configured"] and not gem_status["cooldown_active"]:
            return "gemini", f"Gemini Flash Audio ({gem_status.get('stt_model', gem_status['model'])})", gem_status
        if whisper_engine.is_available():
            info = whisper_engine.get_info()
            return "faster-whisper", "Faster-Whisper (Local CPU Fallback)", {**info, "gemini_notice": gem_status["key_status"]}
        reason = "Gemini API key not set" if not gem_status["configured"] else gem_status.get("last_error") or "Gemini temporarily unavailable"
        return "webspeech", f"Web Speech API Fallback ({reason})", {"key_status": gem_status["key_status"]}

    if whisper_engine.is_available():
        info = whisper_engine.get_info()
        label = "Faster-Whisper (Local CPU)"
        if info.get("is_local_discovered"):
            label += " [Discovered Model]"
        return "faster-whisper", label, info

    gem_status = gemini_service.get_gemini_status()
    if gem_status["configured"] and not gem_status["cooldown_active"]:
        return "gemini", f"Gemini Flash Audio ({gem_status.get('stt_model', gem_status['model'])})", gem_status

    reason = "Wispr API key not set" if not wispr_key else "Local engine unavailable"
    return "webspeech", f"Web Speech API Fallback ({reason})", {"key_status": "Key not set" if not wispr_key else "configured"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Vivasayi AI backend starting...")
    db.init_db()
    init_fts_index()

    # Pre-warm only a model that is already cached. A first-run download must
    # never block HTTP health or the farmer UI when the cache volume is empty.
    if whisper_engine.is_available():
        _, is_local_model = whisper_engine.discover_local_model()
        if is_local_model:
            try:
                whisper_engine.get_whisper_model()
                logger.info("Faster-whisper cached model pre-warmed successfully")
            except Exception as e:
                logger.warning(f"Whisper pre-warm notice: {e}")
        else:
            logger.info("No cached Faster-Whisper model found; download deferred until first voice use")

    active_id, active_label, _ = resolve_stt_provider()
    gem_status = gemini_service.get_gemini_status()
    logger.info(f"Active STT Provider: {active_label} (id={active_id})")
    logger.info(f"Gemini API Key status: {gem_status['key_status']} (model={gem_status['model']})")
    logger.info(f"Wispr API Key status: {'Configured' if WISPR_API_KEY else 'Key not set'}")
    yield
    logger.info("Vivasayi AI backend shutting down...")


app = FastAPI(title="Vivasayi AI Backend", version="0.2.0", lifespan=lifespan)

allowed_origins = [o.strip() for o in CORS_ORIGINS if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=CORS_ORIGIN_REGEX or None,
    allow_credentials="*" not in allowed_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "microphone=(self)")
    return response


# -- Agricultural Tool & Intent Execution Engine --
async def execute_farmer_command(
    text: str,
    language: str,
    context: SessionContext,
    active_stt_id: str,
    active_stt_label: str,
) -> Dict[str, Any]:
    """
    Modular execution pipeline:
    1. Log user speech into persistent SQLite DB.
    2. Extract intent and parameters using local LLM / NLU engine.
    3. If confirmation is received for a pending financial action -> execute or cancel.
    4. Otherwise, execute validated backend tool via ToolRegistry with strict schemas.
    5. Spoken clarification if required parameters are missing.
    6. Confirmation gate before financial writes.
    7. Synthesize spoken response in user's language (Tamil / English).
    8. Return typed UI card protocol. The LLM never invents tool results!
    """
    if language in ("ta", "en", "hi"):
        lang = language
    elif any('\u0b80' <= c <= '\u0bff' for c in text):
        lang = "ta"
    elif any('\u0900' <= c <= '\u097f' for c in text):
        lang = "hi"
    else:
        lang = "en"
    context.active_language = lang

    # Log user utterance to DB volume
    db.log_interaction("user", text, lang, is_demo=False)

    # 1. Intent & parameter extraction
    nlu_result = await extract_intent_with_llm(text, context)
    logger.info(f"NLU Result: intent={nlu_result.intent}, tool={nlu_result.tool_name}, args={nlu_result.arguments}, provider={nlu_result.provider}")
    multi_tool_results = []

    # 2. Handle two-step confirmation for pending actions
    if nlu_result.is_confirmation_response and context.pending_action:
        action = context.pending_action
        if nlu_result.confirmation_action == "confirm":
            tool_name = action["tool_name"]
            args = action["arguments"]
            logger.info(f"User confirmed pending action: {tool_name} with args {args}")
            tool_result = await registry.execute(tool_name, args, confirmed=True, language=lang)
            context.clear_pending_action()
        else:
            logger.info("User cancelled pending financial action")
            context.clear_pending_action()
            tool_result = ToolExecutionResult(
                tool_name=action["tool_name"],
                category="database",
                success=True,
                status="cancelled",
                spoken_text_ta="பதிவு ரத்து செய்யப்பட்டது. உங்கள் கணக்கில் மாற்றம் எதுவும் செய்யப்படவில்லை.",
                spoken_text_en="Transaction cancelled. No changes were made to your accounts.",
                ui_card={
                    "type": "cancelled",
                    "title": "ரத்து செய்யப்பட்டது (Action Cancelled)",
                    "badge": "CANCELLED",
                    "data": {"message": "Transaction was not recorded upon user request."},
                },
            )

    # 3. Multi-intent execution is deliberately limited to read-only tools.
    # Mutations continue through the single-action confirmation path below.
    elif len(nlu_result.tool_calls) > 1:
        safe_multi_tools = {
            "get_weather", "get_market_prices", "get_crop_advisory", "get_crop_info",
            "calculate_fertilizer", "calculate_yield_estimate", "calculate_water_requirement",
            "query_expenses", "query_sales_revenue", "query_household_finances",
            "get_financial_summary", "analyze_farm_profit", "get_farm_memory",
            "get_farm_activities", "navigate_dashboard",
        }
        for call in nlu_result.tool_calls[:3]:
            call_name = call.get("tool_name")
            call_args = dict(call.get("arguments") or {})
            if call_name not in safe_multi_tools or not registry.get_tool(call_name):
                continue
            result = await registry.execute(call_name, call_args, confirmed=False, language=lang)
            multi_tool_results.append((call, result))
            if result.status not in ("success", "help"):
                break
        if multi_tool_results:
            last_call, tool_result = multi_tool_results[-1]
            nlu_result.tool_name = last_call["tool_name"]
            nlu_result.arguments = dict(last_call.get("arguments") or {})
        else:
            tool_result = ToolExecutionResult(
                tool_name="assistant_help",
                category="general",
                success=False,
                status="needs_clarification",
                spoken_text_ta="கோரிக்கைகளை ஒவ்வொன்றாகச் சொல்லுங்கள்.",
                spoken_text_en="Please say those actions one at a time.",
            )

    # 4. Tool execution via Registry
    elif nlu_result.tool_name:
        # Contextual updates
        if nlu_result.arguments.get("crop"):
            context.update_crop(nlu_result.arguments["crop"])
        if nlu_result.arguments.get("selected_district"):
            context.update_district(nlu_result.arguments["selected_district"])
        elif nlu_result.arguments.get("district"):
            context.update_district(nlu_result.arguments["district"])
        elif nlu_result.arguments.get("location") and nlu_result.tool_name != "get_weather":
            context.update_district(nlu_result.arguments["location"])

        # Execute validated tool
        tool_result = await registry.execute(
            nlu_result.tool_name,
            nlu_result.arguments,
            confirmed=False,
            language=lang,
        )

        # Store pending action if tool requires confirmation
        if tool_result.status == "needs_confirmation":
            if tool_result.pending_action and tool_result.pending_action.get("type") == "location_disambiguation":
                context.pending_location_confirmation = tool_result.pending_action
            else:
                context.pending_action = tool_result.pending_action
        else:
            context.clear_pending_action()
            if tool_result.status in ["success", "help"]:
                context.clear_pending_location()

        # Handle pending advisory clarification slot or expense clarification
        if tool_result.status == "needs_clarification" and tool_result.tool_name == "get_crop_advisory":
            missing = (tool_result.ui_card or {}).get("data", {}).get("missing_parameter")
            if missing in ["crop", "location", "growth_stage"]:
                context.pending_advisory_slot = missing
        elif tool_result.status == "needs_clarification" and tool_result.pending_action and tool_result.pending_action.get("type") == "expense_clarification":
            context.pending_expense_clarification = tool_result.pending_action
        elif tool_result.status in ["needs_confirmation", "success", "help"]:
            context.clear_pending_advisory()
            context.clear_pending_expense_clarification()

        if nlu_result.arguments.get("entries"):
            first_crop = nlu_result.arguments["entries"][0].get("crop")
            if first_crop:
                context.update_crop(first_crop)

        if tool_result.tool_name in ("update_farm_memory", "delete_farm_memory"):
            context.hydrate_from_farm_memory()

    # 5. Unknown intent or general query
    else:
        context.clear_pending_action()
        spoken_ta = "வணக்கம்! வானிலை, உர பரிந்துரை, காய்கறி சந்தை விலை, விளைச்சல் அல்லது வரவு-செலவு கணக்கு பற்றி கேட்கலாம்."
        spoken_en = "Hello! You can ask me about weather, fertilizer dosage, mandi market prices, yield estimate, or farm accounts."
        tool_result = ToolExecutionResult(
            tool_name="assistant_help",
            category="general",
            success=True,
            status="help",
            spoken_text_ta=spoken_ta,
            spoken_text_en=spoken_en,
            ui_card={
                "type": "help",
                "title": "விவசாயி AI (Vivasayi AI Assistant)",
                "badge": "VOICE CAPABILITIES",
                "data": {
                    "capabilities": [
                        {"title": "வானிலை (Weather)", "example": "தஞ்சாவூர்ல மழை வருமா?"},
                        {"title": "சந்தை விலை (Mandi Price)", "example": "ஒட்டன்சத்திரம் தக்காளி விலை என்ன?"},
                        {"title": "உர பரிந்துரை (Fertilizer)", "example": "2 ஏக்கர் நெல்லுக்கு உரம் எவ்வளவு?"},
                        {"title": "பயிர் பாதுகாப்பு (Crop Pest)", "example": "நெல் குருத்து பூச்சிக்கு என்ன மருந்து?"},
                        {"title": "கணக்கு பதிவு (Accounts)", "example": "10 மூட்டை நெல் 15000 ரூபாய்க்கு வித்தேன்"},
                    ]
                },
            },
        )

    # 6. Synthesize spoken voice response based strictly on verified tool facts
    if multi_tool_results:
        spoken_parts = [
            await synthesize_grounded_spoken_response(result, language=lang, user_query=text)
            for _, result in multi_tool_results
        ]
        voice_text = " ".join(part for part in spoken_parts if part)
    else:
        voice_text = await synthesize_grounded_spoken_response(tool_result, language=lang, user_query=text)

    # 7. Automatically resolve target dashboard view & active filters
    ui_view = resolve_view_for_tool(
        tool_result.tool_name,
        tool_result.data if isinstance(tool_result.data, dict) else None,
        fallback_view=context.active_view,
    )
    context.active_view = ui_view
    if tool_result.tool_name == "navigate_dashboard" and isinstance(tool_result.data, dict):
        if tool_result.data.get("active_filters"):
            context.active_filters = tool_result.data["active_filters"]
    elif nlu_result.tool_name:
        updated_filters = dict(context.active_filters)
        if nlu_result.arguments.get("crop"):
            updated_filters["crop"] = nlu_result.arguments["crop"]
        if nlu_result.arguments.get("district") or nlu_result.arguments.get("location") or nlu_result.arguments.get("selected_district"):
            updated_filters["district"] = (
                nlu_result.arguments.get("selected_district")
                or nlu_result.arguments.get("district")
                or nlu_result.arguments.get("location")
            )
        if nlu_result.arguments.get("category"):
            updated_filters["category"] = nlu_result.arguments["category"]
        if nlu_result.arguments.get("payment_status_filter"):
            updated_filters["payment_status"] = nlu_result.arguments["payment_status_filter"]
        if nlu_result.arguments.get("date_from") or nlu_result.arguments.get("date_to"):
            updated_filters["date_from"] = nlu_result.arguments.get("date_from")
            updated_filters["date_to"] = nlu_result.arguments.get("date_to")
        context.active_filters = updated_filters

    # Log assistant response to DB volume
    db.log_interaction("assistant", voice_text, lang, is_demo=False)

    return {
        "type": "assistant.response",
        "text": voice_text,
        "language": lang,
        "intent": nlu_result.intent,
        "tool_call": {
            "name": tool_result.tool_name,
            "status": tool_result.status,
            "arguments": nlu_result.arguments,
            "error": tool_result.error,
        },
        "tool_calls": [
            {
                "name": result.tool_name,
                "status": result.status,
                "arguments": call.get("arguments", {}),
                "error": result.error,
            }
            for call, result in multi_tool_results
        ] or None,
        "ui_card": tool_result.ui_card,
        "ui_cards": [result.ui_card for _, result in multi_tool_results if result.ui_card] or None,
        "ui_view": ui_view,
        "view_filters": dict(context.active_filters),
        "pending_confirmation": bool(context.pending_action or context.pending_location_confirmation),
        "active_stt": active_stt_id,
        "provider_info": {
            "stt": active_stt_label,
            "nlu": nlu_result.provider,
            "tool": tool_result.tool_name,
        },
        "is_demo": False,
    }


# -- Health check --
@app.get("/health")
@app.get("/api/health")
async def health():
    active_id, active_label, details = resolve_stt_provider()
    ollama_ok, _ = await check_ollama_status()
    gem_status = gemini_service.get_gemini_status()
    data_gov_key = os.getenv("DATA_GOV_API_KEY", "").strip()
    active_llm_model = (
        f"Gemini ({gem_status['model']})"
        if gem_status["configured"] and not gem_status["cooldown_active"]
        else (OLLAMA_MODEL if ollama_ok else "Rule-Engine Fallback")
    )
    return {
        "status": "ok",
        "stt_provider": STT_PROVIDER,
        "active_stt": active_id,
        "active_stt_label": active_label,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
        "gemini_configured": gem_status["configured"],
        "gemini_key_status": gem_status["key_status"],
        "gemini_model": gem_status["model"],
        "gemini_stt_model": gem_status.get("stt_model", gem_status["model"]),
        "gemini_status": gem_status,
        "data_gov_configured": bool(data_gov_key),
        "data_gov_key_status": "configured" if data_gov_key else "Key not set",
        "faster_whisper_available": whisper_engine.is_available(),
        "whisper_details": details if active_id == "faster-whisper" else None,
        "ollama_available": ollama_ok,
        "active_llm_model": active_llm_model,
        "registered_tools_count": len(registry.get_all_tools()),
    }


@app.get("/config")
@app.get("/api/config")
async def get_config():
    """Return client-safe configuration with real active provider data and tools schema."""
    active_id, active_label, details = resolve_stt_provider()
    ollama_ok, _ = await check_ollama_status()
    gem_status = gemini_service.get_gemini_status()
    data_gov_key = os.getenv("DATA_GOV_API_KEY", "").strip()
    active_llm = (
        f"Gemini ({gem_status['model']})"
        if gem_status["configured"] and not gem_status["cooldown_active"]
        else (f"Ollama ({OLLAMA_MODEL})" if ollama_ok else "Deterministic Rule-Based NLU")
    )
    return {
        "stt_provider": STT_PROVIDER,
        "active_stt": active_id,
        "active_stt_label": active_label,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
        "gemini_configured": gem_status["configured"],
        "gemini_key_status": gem_status["key_status"],
        "gemini_model": gem_status["model"],
        "gemini_stt_model": gem_status.get("stt_model", gem_status["model"]),
        "data_gov_configured": bool(data_gov_key),
        "data_gov_key_status": "configured" if data_gov_key else "Key not set",
        "supported_languages": ["en", "ta", "hi", "auto"],
        "default_language": "auto",
        "faster_whisper_info": details if active_id == "faster-whisper" else None,
        "ollama_available": ollama_ok,
        "active_llm": active_llm,
        "tools": [
            {
                "name": t.name,
                "category": t.category,
                "description": t.description,
                "requires_confirmation": t.requires_confirmation,
            }
            for t in registry.get_all_tools()
        ],
    }


@app.get("/tools")
@app.get("/api/tools")
async def get_tools():
    """List all registered backend tools with their parameters and confirmation requirements."""
    return {"tools": [t.to_json_schema() for t in registry.get_all_tools()]}


@app.get("/transactions")
@app.get("/api/transactions")
async def get_transactions(request: Request, days: int = 30):
    """Retrieve financial transactions summary from SQLite persistence."""
    session_id = request.headers.get("x-vivasayi-session", "")
    try:
        with db.session_scope(session_id):
            return db.get_financial_summary(days=days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/dashboard")
@app.get("/api/dashboard")
async def get_dashboard(
    request: Request,
    date_range: Optional[str] = "30d",
    days: Optional[int] = None,
    crop: Optional[str] = None,
    district: Optional[str] = None,
    category: Optional[str] = None,
    payment_status: Optional[str] = None,
):
    """Return real aggregated dashboard snapshot across overview, advisory, weather, market, expenses, revenue, and profit."""
    session_id = request.headers.get("x-vivasayi-session", "")
    try:
        with db.session_scope(session_id):
            return await build_dashboard_snapshot(
                date_range=date_range,
                days=days,
                crop=crop,
                district=district,
                category=category,
                payment_status=payment_status,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/interactions")
@app.get("/api/interactions")
async def get_interactions(request: Request, limit: int = 20):
    """Retrieve persisted interactions from the database volume."""
    session_id = request.headers.get("x-vivasayi-session", "")
    try:
        with db.session_scope(session_id):
            return {"interactions": db.get_recent_interactions(limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# -- WebSocket: Speech endpoint --
@app.websocket("/ws/speech")
async def websocket_speech(ws: WebSocket):
    if not is_allowed_websocket_origin(ws.headers.get("origin")):
        logger.warning("Rejected WebSocket connection from disallowed origin")
        await ws.close(code=1008, reason="Origin not allowed")
        return
    await ws.accept()
    logger.info("Client WebSocket connected")

    active_id, active_label, details = resolve_stt_provider()
    logger.info(f"Routing speech session to provider: {active_id} ({active_label})")

    if active_id == "wispr":
        await _handle_wispr_session(ws)
    elif active_id in ("faster-whisper", "gemini"):
        await _handle_pcm_stt_session(ws, active_id, active_label, details)
    else:
        await _handle_webspeech_fallback(ws)


async def _handle_faster_whisper_session(ws: WebSocket, details: Dict[str, Any]):
    """Backwards-compatible delegate to parameterized PCM STT session."""
    await _handle_pcm_stt_session(ws, "faster-whisper", "Faster-Whisper (Local CPU)", details)


async def _handle_pcm_stt_session(
    ws: WebSocket,
    stt_mode: str,
    resolved_label: str,
    details: Dict[str, Any],
):
    """Handle buffered 16kHz PCM speech recognition via Faster-Whisper or Gemini Flash Audio."""
    logger.info(f"Starting {stt_mode} speech session")
    audio_buffer = bytearray()
    current_language = "auto"

    try:
        # 1. Receive session config from client
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)
        current_language = config_data.get("language", "auto")
        resolved_session_id, _ = db.activate_session(config_data.get("session_id"))
        db.init_db()
        session_context = SessionContext()
        session_context.hydrate_from_farm_memory()

        # 2. Send ready confirmation with accurate provider metadata
        gem_status = gemini_service.get_gemini_status()
        if stt_mode == "gemini":
            display_label = resolved_label or f"Gemini Flash Audio ({gem_status.get('stt_model', gem_status['model'])})"
            ready_payload = {
                "type": "session.ready",
                "mode": "gemini",
                "active_stt": "gemini",
                "stt_label": display_label,
                "wispr_configured": bool(WISPR_API_KEY),
                "gemini_configured": gem_status["configured"],
                "gemini_key_status": gem_status["key_status"],
                "gemini_model": gem_status["model"],
                "gemini_stt_model": gem_status.get("stt_model", gem_status["model"]),
                "key_status": "configured" if WISPR_API_KEY else "Key not set",
                "notice": None,
                "session_id": resolved_session_id,
            }
        else:
            model_name = details.get("model_name_or_path", "tiny")
            is_local = details.get("is_local_discovered", False)
            display_label = f"Faster-Whisper ({'Cached' if is_local else 'Local'} CPU)"
            ready_payload = {
                "type": "session.ready",
                "mode": "faster-whisper",
                "active_stt": "faster-whisper",
                "stt_label": display_label,
                "wispr_configured": bool(WISPR_API_KEY),
                "gemini_configured": gem_status["configured"],
                "gemini_key_status": gem_status["key_status"],
                "gemini_model": gem_status["model"],
                "key_status": "configured" if WISPR_API_KEY else "Key not set",
                "whisper_model": str(model_name),
                "is_local": is_local,
                "notice": "Wispr API key not set. Local Faster-Whisper engine active." if not WISPR_API_KEY else None,
                "session_id": resolved_session_id,
            }

        await ws.send_json(ready_payload)

        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                logger.info(f"Client disconnected from {stt_mode} session")
                break
            if message["type"] == "websocket.receive":
                # Handle text messages
                if "text" in message and message["text"]:
                    data = json.loads(message["text"])
                    msg_type = data.get("type", "")

                    if msg_type == "audio":
                        # Base64 encoded 16kHz Int16 PCM chunk
                        b64_data = data.get("audio", "")
                        if b64_data:
                            try:
                                chunk_bytes = decode_audio_chunk(b64_data)
                            except ValueError as exc:
                                await ws.send_json({"type": "error", "message": str(exc)})
                                continue
                            if len(audio_buffer) + len(chunk_bytes) > MAX_AUDIO_BUFFER_BYTES:
                                audio_buffer.clear()
                                await ws.send_json({
                                    "type": "error",
                                    "message": "Audio turn is too long. Please try a shorter command.",
                                })
                                continue
                            audio_buffer.extend(chunk_bytes)

                    elif msg_type == "commit":
                        logger.info(f"Commit received ({stt_mode}). Audio buffer length: {len(audio_buffer)} bytes")
                        result = None
                        used_provider = stt_mode

                        if len(audio_buffer) >= 3200:
                            pcm_bytes = bytes(audio_buffer)
                            if stt_mode == "gemini":
                                result = await gemini_service.transcribe_pcm_with_gemini(
                                    pcm_bytes,
                                    language=current_language,
                                )
                                if result is None and whisper_engine.is_available():
                                    logger.info("Gemini STT unavailable; failing over cleanly to local Faster-Whisper.")
                                    loop = asyncio.get_event_loop()
                                    result = await loop.run_in_executor(
                                        None,
                                        whisper_engine.transcribe_pcm,
                                        pcm_bytes,
                                        current_language,
                                    )
                                    used_provider = "faster-whisper"
                                elif result is None:
                                    audio_buffer.clear()
                                    await ws.send_json({
                                        "type": "error",
                                        "message": "Gemini speech transcription unavailable; switching to Web Speech fallback.",
                                    })
                                    continue
                            else:
                                loop = asyncio.get_event_loop()
                                result = await loop.run_in_executor(
                                    None,
                                    whisper_engine.transcribe_pcm,
                                    pcm_bytes,
                                    current_language,
                                )

                            if result and result.get("text"):
                                logger.info(f"{used_provider} transcribed: '{result['text']}' (lang={result['language']})")
                                await ws.send_json({
                                    "type": "transcription.final",
                                    "text": result["text"],
                                    "language": result["language"],
                                    "confidence": result.get("probability", 1.0),
                                    "provider": used_provider,
                                })
                            else:
                                logger.info(f"{used_provider} returned empty transcript")
                                await ws.send_json({
                                    "type": "transcription.final",
                                    "text": "",
                                    "language": current_language,
                                    "provider": used_provider,
                                })
                        else:
                            await ws.send_json({
                                "type": "transcription.final",
                                "text": "",
                                "language": current_language,
                                "provider": stt_mode,
                            })

                        # Reset audio buffer for next conversation turn
                        audio_buffer.clear()

                    elif msg_type == "process_command":
                        try:
                            text = normalized_command_text(data.get("text", ""))
                        except ValueError as exc:
                            await ws.send_json({"type": "error", "message": str(exc)})
                            continue
                        lang = data.get("language", current_language)
                        response = await execute_farmer_command(
                            text=text,
                            language=lang,
                            context=session_context,
                            active_stt_id=stt_mode,
                            active_stt_label=display_label,
                        )
                        await ws.send_json(response)

                    elif msg_type == "language.change":
                        current_language = data.get("language", "auto")
                        logger.info(f"Language changed to: {current_language}")
                        await ws.send_json({
                            "type": "language.changed",
                            "language": current_language,
                        })

                    elif msg_type == "view.sync":
                        synced_view = str(data.get("view", "")).lower().strip()
                        if synced_view in DASHBOARD_VIEWS:
                            session_context.active_view = synced_view
                        if isinstance(data.get("filters"), dict):
                            session_context.active_filters.update(data["filters"])

                    elif msg_type == "session.end":
                        break

    except WebSocketDisconnect:
        logger.info(f"Client disconnected from {stt_mode} session")
    except Exception as e:
        logger.error(f"Error in {stt_mode} session: {e}")
        try:
            await ws.send_json({"type": "error", "message": "Speech recognition encountered an error."})
        except Exception:
            pass


async def _handle_wispr_session(ws: WebSocket):
    """Proxy audio to Wispr Flow and execute validated agricultural tools."""
    import websockets

    wispr_ws = None
    try:
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)

        language = config_data.get("language", "auto")
        resolved_session_id, _ = db.activate_session(config_data.get("session_id"))
        db.init_db()
        wispr_language = language if language != "auto" else "en"

        api_key_encoded = WISPR_API_KEY
        if not api_key_encoded.startswith("Bearer "):
            api_key_encoded = f"Bearer {api_key_encoded}"

        import urllib.parse
        encoded_key = urllib.parse.quote(api_key_encoded)
        wispr_url = f"{WISPR_WS_URL}?api_key={encoded_key}"

        wispr_ws = await websockets.connect(wispr_url)
        logger.info("Connected to Wispr Flow API")

        start_msg = {
            "type": "start",
            "language": wispr_language,
            "context": {
                "app": {"name": "Vivasayi AI", "type": "ai"},
                "dictionary_context": [
                    "Vivasayi", "விவசாயி", "paddy", "ragi", "urad", "neem",
                    "drip irrigation", "NPK", "urea", "vermicompost"
                ],
            },
        }
        await wispr_ws.send(json.dumps(start_msg))

        auth_response = await asyncio.wait_for(wispr_ws.recv(), timeout=10.0)
        auth_data = json.loads(auth_response)
        logger.info(f"Wispr Auth response: {auth_data}")

        await ws.send_json({
            "type": "session.ready",
            "mode": "wispr",
            "active_stt": "wispr",
            "stt_label": "Wispr Flow (Cloud)",
            "wispr_configured": True,
            "key_status": "configured",
            "session_id": resolved_session_id,
        })

        current_language = language
        session_context = SessionContext()
        session_context.hydrate_from_farm_memory()

        async def wispr_to_client():
            nonlocal current_language
            try:
                async for message in wispr_ws:
                    data = json.loads(message)
                    msg_type = data.get("type", "")

                    if msg_type == "transcription":
                        is_final = data.get("is_final", False)
                        text = data.get("text", "")
                        if is_final:
                            await ws.send_json({
                                "type": "transcription.final",
                                "text": text,
                                "language": current_language,
                                "confidence": data.get("confidence", 0.0),
                                "provider": "wispr",
                            })
                        else:
                            await ws.send_json({
                                "type": "transcription.partial",
                                "text": text,
                                "language": current_language,
                                "provider": "wispr",
                            })
                    elif msg_type == "error":
                        await ws.send_json({
                            "type": "error",
                            "message": data.get("message", "Wispr API error"),
                        })
            except websockets.exceptions.ConnectionClosed:
                logger.info("Wispr connection closed")
            except Exception as e:
                logger.error(f"Wispr->Client error: {e}")

        async def client_to_wispr():
            nonlocal current_language
            try:
                while True:
                    message = await ws.receive()
                    if message["type"] == "websocket.disconnect":
                        logger.info("Client disconnected from Wispr session")
                        break
                    if message["type"] == "websocket.receive":
                        if "text" in message and message["text"]:
                            data = json.loads(message["text"])
                            msg_type = data.get("type", "")

                            if msg_type == "audio":
                                audio_b64 = data.get("audio", "")
                                try:
                                    decode_audio_chunk(audio_b64)
                                except ValueError as exc:
                                    await ws.send_json({"type": "error", "message": str(exc)})
                                    continue
                                position = data.get("position", 0)
                                await wispr_ws.send(json.dumps({
                                    "type": "append",
                                    "audio": audio_b64,
                                    "position": position,
                                }))
                            elif msg_type == "commit":
                                total = data.get("total_packets", 0)
                                await wispr_ws.send(json.dumps({
                                    "type": "commit",
                                    "total_packets": total,
                                }))
                            elif msg_type == "process_command":
                                try:
                                    text = normalized_command_text(data.get("text", ""))
                                except ValueError as exc:
                                    await ws.send_json({"type": "error", "message": str(exc)})
                                    continue
                                lang = data.get("language", current_language)
                                response = await execute_farmer_command(
                                    text=text,
                                    language=lang,
                                    context=session_context,
                                    active_stt_id="wispr",
                                    active_stt_label="Wispr Flow (Cloud)",
                                )
                                await ws.send_json(response)
                            elif msg_type == "language.change":
                                current_language = data.get("language", "auto")
                                await ws.send_json({
                                    "type": "language.changed",
                                    "language": current_language,
                                })
                            elif msg_type == "view.sync":
                                synced_view = str(data.get("view", "")).lower().strip()
                                if synced_view in DASHBOARD_VIEWS:
                                    session_context.active_view = synced_view
                                if isinstance(data.get("filters"), dict):
                                    session_context.active_filters.update(data["filters"])
                            elif msg_type == "session.end":
                                break
            except WebSocketDisconnect:
                logger.info("Client disconnected from Wispr session")
            except Exception as e:
                logger.error(f"Client->Wispr error: {e}")

        await asyncio.gather(wispr_to_client(), client_to_wispr(), return_exceptions=True)

    except Exception as e:
        logger.error(f"Wispr session error: {e}")
        try:
            await ws.send_json({"type": "error", "message": "Wispr Flow connection encountered an error."})
        except Exception:
            pass
    finally:
        if wispr_ws:
            await wispr_ws.close()


async def _handle_webspeech_fallback(ws: WebSocket):
    """Handle Web Speech API fallback mode and execute modular agricultural tools."""
    logger.info("Using Web Speech API fallback mode")

    try:
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)
        resolved_session_id, _ = db.activate_session(config_data.get("session_id"))
        db.init_db()
        session_context = SessionContext()
        session_context.hydrate_from_farm_memory()

        active_id, active_label, _ = resolve_stt_provider()
        gem_status = gemini_service.get_gemini_status()

        await ws.send_json({
            "type": "session.ready",
            "mode": "webspeech",
            "active_stt": "webspeech",
            "stt_label": active_label,
            "wispr_configured": bool(WISPR_API_KEY),
            "gemini_configured": gem_status["configured"],
            "gemini_key_status": gem_status["key_status"],
            "gemini_model": gem_status["model"],
            "key_status": "configured" if WISPR_API_KEY else "Key not set",
            "notice": "Wispr API key not set. Using Web Speech API fallback." if not WISPR_API_KEY else None,
            "session_id": resolved_session_id,
        })

        while True:
            message = await ws.receive_text()
            data = json.loads(message)
            msg_type = data.get("type", "")

            if msg_type == "process_command":
                try:
                    text = normalized_command_text(data.get("text", ""))
                except ValueError as exc:
                    await ws.send_json({"type": "error", "message": str(exc)})
                    continue
                language = data.get("language", "en")
                response = await execute_farmer_command(
                    text=text,
                    language=language,
                    context=session_context,
                    active_stt_id="webspeech",
                    active_stt_label=active_label,
                )
                await ws.send_json(response)

            elif msg_type == "language.change":
                await ws.send_json({
                    "type": "language.changed",
                    "language": data.get("language", "auto"),
                })

            elif msg_type == "view.sync":
                synced_view = str(data.get("view", "")).lower().strip()
                if synced_view in DASHBOARD_VIEWS:
                    session_context.active_view = synced_view
                if isinstance(data.get("filters"), dict):
                    session_context.active_filters.update(data["filters"])

            elif msg_type == "session.end":
                break

    except WebSocketDisconnect:
        logger.info("Client disconnected (webspeech mode)")
    except Exception as e:
        logger.error(f"WebSpeech fallback error: {e}")


# -- Single-Container Cloud SPA Serving (enabled only when STATIC_DIR contains built frontend) --
_static_dir = Path(os.getenv("STATIC_DIR", "/app/static"))
if _static_dir.is_dir() and (_static_dir / "index.html").is_file():
    _static_root = _static_dir.resolve()
    _assets_dir = _static_root / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="static-assets")

    @app.get("/")
    async def serve_spa_root():
        return FileResponse(_static_root / "index.html")

    @app.get("/{full_path:path}")
    async def serve_spa_fallback(full_path: str):
        clean_path = full_path.lstrip("/")
        if clean_path == "api" or clean_path.startswith("api/") or clean_path == "ws" or clean_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (_static_root / clean_path).resolve()
        try:
            candidate.relative_to(_static_root)
        except ValueError:
            return FileResponse(_static_root / "index.html")
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_static_root / "index.html")
