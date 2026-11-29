import os
import json
import asyncio
import base64
import logging
from contextlib import asynccontextmanager
from typing import Tuple, Dict, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from . import db
from . import whisper_engine

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("vivasayi")

WISPR_API_KEY = os.getenv("WISPR_API_KEY", "")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,*").split(",")
STT_PROVIDER = os.getenv("STT_PROVIDER", "faster-whisper" if whisper_engine.is_available() else "wispr")

WISPR_WS_URL = "wss://platform-api.wisprflow.ai/api/v1/dash/ws"


def resolve_stt_provider() -> Tuple[str, str, Dict[str, Any]]:
    """
    Resolve the active STT provider according to priority:
    1. Wispr Flow: if requested and WISPR_API_KEY is configured.
    2. Faster-Whisper: local high-performance engine using discovered/cached models.
    3. Web Speech API: browser-native fallback.
    Never misrepresents fallback usage.
    """
    if STT_PROVIDER == "wispr" and WISPR_API_KEY:
        return "wispr", "Wispr Flow (Cloud)", {"key_status": "configured"}

    if whisper_engine.is_available():
        info = whisper_engine.get_info()
        label = "Faster-Whisper (Local CPU)"
        if info.get("is_local_discovered"):
            label += " [Discovered Model]"
        return "faster-whisper", label, info

    reason = "Wispr API key not set" if not WISPR_API_KEY else "Local engine unavailable"
    return "webspeech", f"Web Speech API Fallback ({reason})", {"key_status": "Key not set" if not WISPR_API_KEY else "configured"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Vivasayi AI backend starting...")
    db.init_db()

    # Pre-warm or discover whisper engine in background
    if whisper_engine.is_available():
        try:
            whisper_engine.get_whisper_model()
            logger.info("Faster-whisper engine pre-warmed successfully")
        except Exception as e:
            logger.warning(f"Whisper pre-warm notice: {e}")

    active_id, active_label, _ = resolve_stt_provider()
    logger.info(f"Active STT Provider: {active_label} (id={active_id})")
    logger.info(f"Wispr API Key status: {'Configured' if WISPR_API_KEY else 'Key not set'}")
    yield
    logger.info("Vivasayi AI backend shutting down...")


app = FastAPI(title="Vivasayi AI Backend", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in CORS_ORIGINS],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -- Demo response generator --
DEMO_RESPONSES = {
    "ta": "வணக்கம்! இது விவசாயி AI-ன் டெமோ பதில். உங்கள் விவசாய உதவியாளர் இங்கே தயாராக உள்ளார்.",
    "en": "Hello! This is a demo response from Vivasayi AI. Your agricultural assistant is ready to help you with crop advice, weather updates, and market prices.",
    "auto": "Hello! This is a demo response from Vivasayi AI. Unga vivasaaya udhaviyaalar thayaaraaga irukkaar.",
}


def get_demo_response(text: str, language: str = "en") -> dict:
    """Generate a clearly labelled demo response."""
    lang = language if language in DEMO_RESPONSES else "en"
    return {
        "type": "assistant.response",
        "text": f"[DEMO] {DEMO_RESPONSES[lang]}",
        "language": lang,
        "is_demo": True,
    }


# -- Health check --
@app.get("/health")
async def health():
    active_id, active_label, details = resolve_stt_provider()
    return {
        "status": "ok",
        "stt_provider": STT_PROVIDER,
        "active_stt": active_id,
        "active_stt_label": active_label,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
        "faster_whisper_available": whisper_engine.is_available(),
        "whisper_details": details,
    }


@app.get("/config")
async def get_config():
    """Return client-safe configuration with real active provider data."""
    active_id, active_label, details = resolve_stt_provider()
    return {
        "stt_provider": STT_PROVIDER,
        "active_stt": active_id,
        "active_stt_label": active_label,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
        "supported_languages": ["en", "ta", "auto"],
        "default_language": "auto",
        "faster_whisper_info": details if active_id == "faster-whisper" else None,
    }


@app.get("/interactions")
async def get_interactions(limit: int = 20):
    """Retrieve persisted interactions from the database volume."""
    return {"interactions": db.get_recent_interactions(limit)}


# -- WebSocket: Speech endpoint --
@app.websocket("/ws/speech")
async def websocket_speech(ws: WebSocket):
    await ws.accept()
    logger.info("Client WebSocket connected")

    active_id, active_label, details = resolve_stt_provider()
    logger.info(f"Routing speech session to provider: {active_id} ({active_label})")

    if active_id == "wispr":
        await _handle_wispr_session(ws)
    elif active_id == "faster-whisper":
        await _handle_faster_whisper_session(ws, details)
    else:
        await _handle_webspeech_fallback(ws)


async def _handle_faster_whisper_session(ws: WebSocket, details: Dict[str, Any]):
    """Handle speech recognition locally using faster-whisper."""
    logger.info("Starting faster-whisper local speech session")
    audio_buffer = bytearray()
    current_language = "auto"

    try:
        # 1. Receive session config from client
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)
        current_language = config_data.get("language", "auto")

        # 2. Send ready confirmation with accurate provider metadata
        model_name = details.get("model_name_or_path", "tiny")
        is_local = details.get("is_local_discovered", False)
        display_label = f"Faster-Whisper ({'Cached' if is_local else 'Local'} CPU)"

        await ws.send_json({
            "type": "session.ready",
            "mode": "faster-whisper",
            "active_stt": "faster-whisper",
            "stt_label": display_label,
            "wispr_configured": bool(WISPR_API_KEY),
            "key_status": "configured" if WISPR_API_KEY else "Key not set",
            "whisper_model": str(model_name),
            "is_local": is_local,
            "notice": "Wispr API key not set. Local Faster-Whisper engine active." if not WISPR_API_KEY else None,
        })

        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                logger.info("Client disconnected from faster-whisper session")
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
                            chunk_bytes = base64.b64decode(b64_data)
                            audio_buffer.extend(chunk_bytes)

                    elif msg_type == "commit":
                        # Silence detected / speech ended: run faster-whisper transcription
                        logger.info(f"Commit received. Audio buffer length: {len(audio_buffer)} bytes")
                        if len(audio_buffer) >= 3200:
                            loop = asyncio.get_event_loop()
                            # Transcribe in executor to avoid blocking the event loop
                            result = await loop.run_in_executor(
                                None,
                                whisper_engine.transcribe_pcm,
                                bytes(audio_buffer),
                                current_language,
                            )

                            if result and result.get("text"):
                                logger.info(f"Faster-whisper transcribed: '{result['text']}' (lang={result['language']})")
                                await ws.send_json({
                                    "type": "transcription.final",
                                    "text": result["text"],
                                    "language": result["language"],
                                    "confidence": result.get("probability", 1.0),
                                    "provider": "faster-whisper",
                                })
                            else:
                                logger.info("Faster-whisper returned empty transcript")
                                await ws.send_json({
                                    "type": "transcription.final",
                                    "text": "",
                                    "language": current_language,
                                    "provider": "faster-whisper",
                                })
                        else:
                            await ws.send_json({
                                "type": "transcription.final",
                                "text": "",
                                "language": current_language,
                                "provider": "faster-whisper",
                            })
                        
                        # Reset audio buffer for next conversation turn
                        audio_buffer.clear()

                    elif msg_type == "process_command":
                        # Spoken query command processing
                        text = data.get("text", "")
                        lang = data.get("language", current_language)
                        db.log_interaction("user", text, lang, is_demo=False)
                        response = get_demo_response(text, lang)
                        db.log_interaction("assistant", response["text"], response["language"], is_demo=True)
                        response["active_stt"] = "faster-whisper"
                        await ws.send_json(response)

                    elif msg_type == "language.change":
                        current_language = data.get("language", "auto")
                        logger.info(f"Language changed to: {current_language}")
                        await ws.send_json({
                            "type": "language.changed",
                            "language": current_language,
                        })

                    elif msg_type == "session.end":
                        break

    except WebSocketDisconnect:
        logger.info("Client disconnected from faster-whisper session")
    except Exception as e:
        logger.error(f"Error in faster-whisper session: {e}")
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass


async def _handle_wispr_session(ws: WebSocket):
    """Proxy audio to Wispr Flow and return transcriptions + demo responses."""
    import websockets

    wispr_ws = None
    try:
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)
        logger.info(f"Wispr session config: {config_data}")

        language = config_data.get("language", "auto")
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
        })

        current_language = language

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
                                text = data.get("text", "")
                                lang = data.get("language", current_language)
                                db.log_interaction("user", text, lang, is_demo=False)
                                response = get_demo_response(text, lang)
                                db.log_interaction("assistant", response["text"], response["language"], is_demo=True)
                                response["active_stt"] = "wispr"
                                await ws.send_json(response)
                            elif msg_type == "language.change":
                                current_language = data.get("language", "auto")
                                await ws.send_json({
                                    "type": "language.changed",
                                    "language": current_language,
                                })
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
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        if wispr_ws:
            await wispr_ws.close()


async def _handle_webspeech_fallback(ws: WebSocket):
    """Handle Web Speech API fallback mode."""
    logger.info("Using Web Speech API fallback mode")

    try:
        config_msg = await ws.receive_text()
        logger.info(f"WebSpeech config: {config_msg}")

        active_id, active_label, _ = resolve_stt_provider()

        await ws.send_json({
            "type": "session.ready",
            "mode": "webspeech",
            "active_stt": "webspeech",
            "stt_label": active_label,
            "wispr_configured": bool(WISPR_API_KEY),
            "key_status": "configured" if WISPR_API_KEY else "Key not set",
            "notice": "Wispr API key not set. Using Web Speech API fallback." if not WISPR_API_KEY else None,
        })

        while True:
            message = await ws.receive_text()
            data = json.loads(message)
            msg_type = data.get("type", "")

            if msg_type == "process_command":
                text = data.get("text", "")
                language = data.get("language", "en")
                db.log_interaction("user", text, language, is_demo=False)
                response = get_demo_response(text, language)
                db.log_interaction("assistant", response["text"], response["language"], is_demo=True)
                response["active_stt"] = "webspeech"
                await ws.send_json(response)

            elif msg_type == "language.change":
                await ws.send_json({
                    "type": "language.changed",
                    "language": data.get("language", "auto"),
                })

            elif msg_type == "session.end":
                break

    except WebSocketDisconnect:
        logger.info("Client disconnected (webspeech mode)")
    except Exception as e:
        logger.error(f"WebSpeech fallback error: {e}")
