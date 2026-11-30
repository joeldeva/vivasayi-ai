"""
Official Google GenAI (google-genai) Service Layer for Vivasayi AI.

Provides:
1. Primary LLM Intent Extraction & Structured Tool Calling (Gemini Flash) when GEMINI_API_KEY is set.
2. Strictly Tool-Grounded Voice Response Synthesis (never alters/invents numbers, dosages, or prices).
3. Optional Cloud Audio Transcription (16kHz PCM -> WAV -> Gemini Multimodal STT) for lightweight cloud deployments.

Zero-config guarantee:
- Missing GEMINI_API_KEY, rate limits (429), auth failures, or network timeouts NEVER crash the backend.
- Cleanly falls back to Ollama / Deterministic SemanticRuleExtractor (NLU) and Faster-Whisper / Web Speech (STT).
- Credentials are strictly read server-side from environment variables and never exposed to clients.
"""

import asyncio
import hashlib
import io
import json
import logging
import os
import time
import wave
from typing import Any, Dict, List, Optional

logger = logging.getLogger("vivasayi.gemini")

try:
    from google import genai
    from google.genai import types
    _GENAI_AVAILABLE = True
except ImportError:
    genai = None  # type: ignore
    types = None  # type: ignore
    _GENAI_AVAILABLE = False

_client_cache: Dict[str, Any] = {}
_rate_limit_until: float = 0.0
_last_error_reason: Optional[str] = None


def is_sdk_available() -> bool:
    return _GENAI_AVAILABLE


def get_gemini_api_key() -> str:
    """Read GEMINI_API_KEY dynamically from env; never hardcode or log raw secrets."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview"


def get_gemini_stt_model() -> str:
    return (
        os.getenv("GEMINI_STT_MODEL", "gemini-3.1-flash-lite-preview").strip()
        or "gemini-3.1-flash-lite-preview"
    )


def is_gemini_configured() -> bool:
    return _GENAI_AVAILABLE and bool(get_gemini_api_key())


def is_in_cooldown() -> bool:
    return time.monotonic() < _rate_limit_until


def reset_gemini_state() -> None:
    """Clear cached client instances and cooldown timers (mainly for tests/key rotation)."""
    global _rate_limit_until, _last_error_reason
    _client_cache.clear()
    _rate_limit_until = 0.0
    _last_error_reason = None


def get_gemini_status() -> Dict[str, Any]:
    """Return client-safe Gemini availability & key status without exposing secret values."""
    key_set = bool(get_gemini_api_key())
    cooling = is_in_cooldown()
    return {
        "sdk_available": _GENAI_AVAILABLE,
        "configured": is_gemini_configured(),
        "key_status": "configured" if key_set else "Key not set",
        "model": get_gemini_model(),
        "stt_model": get_gemini_stt_model(),
        "in_cooldown": cooling,
        "cooldown_active": cooling,
        "last_notice": _last_error_reason,
        "last_error": _last_error_reason,
    }


def _get_client() -> Optional[Any]:
    if not _GENAI_AVAILABLE:
        return None
    api_key = get_gemini_api_key()
    if not api_key:
        return None
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
    if key_hash not in _client_cache:
        _client_cache[key_hash] = genai.Client(api_key=api_key)
    return _client_cache[key_hash]


def _handle_gemini_exception(exc: Exception, operation: str) -> None:
    global _rate_limit_until, _last_error_reason
    msg = f"{type(exc).__name__}: {exc}".lower()
    if "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate" in msg:
        _rate_limit_until = time.monotonic() + 30.0
        _last_error_reason = "Rate limited (falling back for 30s)"
        logger.warning(f"Gemini {operation} rate-limited; cooling down 30s before retry.")
    elif "401" in msg or "403" in msg or "api_key_invalid" in msg or "permission" in msg:
        _rate_limit_until = time.monotonic() + 60.0
        _last_error_reason = "Invalid or unauthorized API key"
        logger.warning(f"Gemini {operation} authentication rejected; falling back gracefully.")
    elif isinstance(exc, asyncio.TimeoutError) or "timeout" in msg:
        _last_error_reason = "Request timed out"
        logger.warning(f"Gemini {operation} timed out; falling back.")
    else:
        _last_error_reason = type(exc).__name__
        logger.warning(f"Gemini {operation} failed ({type(exc).__name__}); falling back.")


def _sanitize_schema_for_gemini(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Convert ParameterSchema dict to clean Gemini FunctionDeclaration parameters JSON schema."""
    props = {}
    for pname, pinfo in (schema.get("properties") or {}).items():
        ptype = str(pinfo.get("type", "string")).upper()
        if ptype not in ("STRING", "NUMBER", "INTEGER", "BOOLEAN", "ARRAY", "OBJECT"):
            ptype = "STRING"
        prop_def: Dict[str, Any] = {
            "type": ptype,
            "description": str(pinfo.get("description", ""))[:200],
        }
        if ptype == "ARRAY":
            prop_def["items"] = pinfo.get("items") or {
                "type": "OBJECT",
                "properties": {
                    "item": {"type": "STRING"},
                    "amount": {"type": "NUMBER"},
                    "category": {"type": "STRING"},
                    "crop": {"type": "STRING"},
                },
            }
        elif ptype == "OBJECT" and not pinfo.get("properties"):
            prop_def["properties"] = {
                "key": {"type": "STRING"},
                "value": {"type": "STRING"},
            }
        if pinfo.get("enum"):
            prop_def["enum"] = list(pinfo["enum"])
        props[pname] = prop_def
    return {
        "type": "OBJECT",
        "properties": props,
        "required": list(schema.get("required") or []),
    }


def _build_function_declarations(tools_schema: List[Dict[str, Any]]) -> List[Any]:
    decls = []
    for item in tools_schema:
        fn = item.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        decls.append(
            types.FunctionDeclaration(
                name=name,
                description=str(fn.get("description", ""))[:240],
                parameters_json_schema=_sanitize_schema_for_gemini(fn.get("parameters") or {}),
            )
        )
    return decls


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw 16kHz Int16 mono PCM audio in a standard WAV container in memory."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


async def extract_intent_with_gemini(
    text: str,
    context_summary: Dict[str, Any],
    tools_schema: List[Dict[str, Any]],
    valid_tool_names: Optional[set] = None,
    timeout_seconds: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """
    Extract multilingual (Tamil, English, Hindi, Tanglish) intent and structured backend tool call
    using Gemini Flash via google-genai SDK. Returns None on missing key, rate limit, or error.
    """
    if not is_gemini_configured() or is_in_cooldown():
        return None

    client = _get_client()
    if client is None:
        return None

    timeout = timeout_seconds or float(os.getenv("GEMINI_TIMEOUT", "8.0"))
    model = get_gemini_model()

    system_prompt = (
        "You are the NLU router for Vivasayi AI, a voice-first agricultural assistant for Indian farmers.\n"
        "Understand Tamil, English, Hindi, and Tanglish (code-mixed Tamil written in Latin or Tamil script).\n"
        "Your ONLY job is to choose the required backend tool function call(s) and extract exact parameters from the utterance.\n"
        "Rules:\n"
        "- When the farmer clearly asks for multiple independent actions, emit each required function call in spoken order (maximum 3).\n"
        "- NEVER invent prices, dosages, weather data, dates, expenses, sales, or profile fields not stated by the user or session context.\n"
        "- If the utterance is a greeting or unclear request without a matching tool, do NOT call a tool.\n"
        f"- Active session context: {json.dumps(context_summary, ensure_ascii=False)}"
    )

    try:
        declarations = _build_function_declarations(tools_schema)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=[types.Tool(function_declarations=declarations)],
            temperature=0.0,
            max_output_tokens=256,
        )

        response = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=model,
                contents=text,
                config=config,
            ),
            timeout=timeout,
        )

        global _last_error_reason
        _last_error_reason = None

        fcalls = getattr(response, "function_calls", None) or []
        valid_calls = []
        for fc in fcalls:
            fn_name = getattr(fc, "name", None)
            if fn_name and (valid_tool_names is None or fn_name in valid_tool_names):
                args = dict(getattr(fc, "args", None) or {})
                valid_calls.append({"tool_name": fn_name, "arguments": args})
                if len(valid_calls) >= 3:
                    break
        if valid_calls:
            first = valid_calls[0]
            return {
                "intent": "multi_intent" if len(valid_calls) > 1 else first["tool_name"],
                "tool_name": first["tool_name"],
                "arguments": first["arguments"],
                "tool_calls": valid_calls,
                "provider": f"Gemini ({model})",
            }

        # Fallback: parse JSON text if model replied inline without tool call object
        raw_txt = (getattr(response, "text", None) or "").strip()
        if raw_txt.startswith("{") and raw_txt.endswith("}"):
            parsed = json.loads(raw_txt)
            parsed_calls = [
                {"tool_name": c.get("tool_name"), "arguments": dict(c.get("arguments") or {})}
                for c in (parsed.get("tool_calls") or [])[:3]
                if c.get("tool_name") and (valid_tool_names is None or c.get("tool_name") in valid_tool_names)
            ]
            if parsed_calls:
                first = parsed_calls[0]
                return {
                    "intent": "multi_intent" if len(parsed_calls) > 1 else first["tool_name"],
                    "tool_name": first["tool_name"],
                    "arguments": first["arguments"],
                    "tool_calls": parsed_calls,
                    "provider": f"Gemini ({model})",
                }
            tname = parsed.get("tool_name") or parsed.get("intent")
            if tname and (valid_tool_names is None or tname in valid_tool_names):
                return {
                    "intent": tname,
                    "tool_name": tname,
                    "arguments": dict(parsed.get("arguments") or {}),
                    "provider": f"Gemini ({model})",
                }

        return None
    except Exception as exc:
        _handle_gemini_exception(exc, "intent_extraction")
        return None


async def synthesize_grounded_response_with_gemini(
    base_spoken_text: str,
    tool_name: str,
    tool_data: Dict[str, Any],
    language: str = "ta",
    user_query: str = "",
    timeout_seconds: Optional[float] = None,
) -> Optional[str]:
    """
    Generate a natural, voice-ready response strictly grounded in validated backend tool facts.
    Returns None if unavailable/timed out/invalid so deterministic tool text is always preserved.
    """
    if not is_gemini_configured() or is_in_cooldown() or not base_spoken_text:
        return None

    client = _get_client()
    if client is None:
        return None

    timeout = timeout_seconds or float(os.getenv("GEMINI_TTS_TIMEOUT", "4.0"))
    model = get_gemini_model()
    target_lang = {"ta": "Tamil", "hi": "Hindi"}.get(language, "English")

    prompt = (
        f"Farmer asked: {user_query}\n"
        f"Verified backend tool '{tool_name}' returned exact facts:\n"
        f"{json.dumps(tool_data, ensure_ascii=False, default=str)[:2500]}\n"
        f"Reference spoken output: {base_spoken_text}\n\n"
        f"Write a natural, warm, concise voice response (1-3 short sentences, NO markdown/asterisks) in {target_lang}.\n"
        "STRICT RULES:\n"
        "1. State ONLY numbers, prices, dates, dosages, locations, crops, and sources present in the facts above.\n"
        "2. Preserve any 'Key not set', 'STALE', '[PROJECTION]', or helpline notices faithfully.\n"
        "3. Never fabricate missing costs, prices, diagnoses, or profile fields."
    )

    try:
        config = types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=220,
        )
        response = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=model,
                contents=prompt,
                config=config,
            ),
            timeout=timeout,
        )
        out_text = (getattr(response, "text", None) or "").strip()
        if out_text and len(out_text) >= 8:
            return out_text
        return None
    except Exception as exc:
        _handle_gemini_exception(exc, "grounded_response")
        return None


async def transcribe_pcm_with_gemini(
    pcm_bytes: bytes,
    language: str = "auto",
    timeout_seconds: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """
    Optional cloud audio transcription via Gemini Flash multimodal audio understanding.
    Converts 16kHz 16-bit mono PCM -> WAV and transcribes Tamil, English, Hindi, or Tanglish speech.
    Returns None on missing key, rate limit, or API failure so Whisper/WebSpeech fallback runs.
    """
    if not pcm_bytes or len(pcm_bytes) < 3200:
        return {"text": "", "language": language, "probability": 0.0, "provider": "gemini"}

    if not is_gemini_configured() or is_in_cooldown():
        return None

    client = _get_client()
    if client is None:
        return None

    timeout = timeout_seconds or float(os.getenv("GEMINI_STT_TIMEOUT", "20.0"))
    model = get_gemini_stt_model()
    wav_bytes = pcm16_to_wav_bytes(pcm_bytes, sample_rate=16000)

    lang_hint = (
        "Tamil script (or Tanglish if spoken in English)"
        if language == "ta"
        else (
            "Hindi in Devanagari script"
            if language == "hi"
            else ("English" if language == "en" else "Tamil, English, Hindi, or Tanglish")
        )
    )
    prompt = (
        f"Transcribe the farmer's speech verbatim in {lang_hint}. "
        "Preserve code-mixed agricultural words and render likely Tamil/Tanglish terms accurately; "
        "common examples include nellu (paddy), urea, coolie, thakkali (tomato), and Thanjavur. "
        "Do not translate the farmer's request. "
        "If the audio contains only silence or background noise, return an empty string for text. "
        'Respond strictly as JSON: {"text": "<transcript>", "language": "ta" | "en" | "hi"}.'
    )

    try:
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0,
            max_output_tokens=160,
        )
        response = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=model,
                contents=[
                    types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                    prompt,
                ],
                config=config,
            ),
            timeout=timeout,
        )

        raw = (getattr(response, "text", None) or "").strip()
        if not raw:
            return {"text": "", "language": language, "probability": 0.0, "provider": "gemini"}

        parsed = json.loads(raw)
        txt = str(parsed.get("text") or "").strip()
        det_lang = str(parsed.get("language") or ("ta" if any("\u0b80" <= c <= "\u0bff" for c in txt) else "en")).lower()
        if det_lang not in ("ta", "en"):
            det_lang = "en"

        return {
            "text": txt,
            "language": det_lang,
            "probability": 0.95 if txt else 0.0,
            "provider": "gemini",
        }
    except Exception as exc:
        _handle_gemini_exception(exc, "audio_transcription")
        return None
