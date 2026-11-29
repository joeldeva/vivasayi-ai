import os
import json
import asyncio
import base64
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from . import db

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("vivasayi")

WISPR_API_KEY = os.getenv("WISPR_API_KEY", "")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,*").split(",")
STT_PROVIDER = os.getenv("STT_PROVIDER", "wispr")

WISPR_WS_URL = "wss://platform-api.wisprflow.ai/api/v1/dash/ws"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Vivasayi AI backend starting...")
    db.init_db()
    logger.info(f"STT Provider: {STT_PROVIDER}")
    logger.info(f"Wispr API Key status: {'Configured' if WISPR_API_KEY else 'Key not set'}")
    yield
    logger.info("Vivasayi AI backend shutting down...")


app = FastAPI(title="Vivasayi AI Backend", version="0.1.0", lifespan=lifespan)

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
    return {
        "status": "ok",
        "stt_provider": STT_PROVIDER,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
    }


@app.get("/config")
async def get_config():
    """Return client-safe configuration."""
    return {
        "stt_provider": STT_PROVIDER,
        "wispr_configured": bool(WISPR_API_KEY),
        "key_status": "configured" if WISPR_API_KEY else "Key not set",
        "supported_languages": ["en", "ta", "auto"],
        "default_language": "auto",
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

    if STT_PROVIDER == "wispr" and WISPR_API_KEY:
        await _handle_wispr_session(ws)
    else:
        await _handle_webspeech_fallback(ws)


async def _handle_wispr_session(ws: WebSocket):
    """Proxy audio to Wispr Flow and return transcriptions + demo responses.
    
    Wispr Flow protocol:
    1. Connect with api_key in query param
    2. Send {"type": "start", "language": "ta"} (or "auth" type)
    3. Wait for {"status": "auth"} confirmation
    4. Stream {"type": "append", "audio": "<base64>", "position": N}
    5. Send {"type": "commit", "total_packets": N} to end
    6. Receive {"type": "transcription", "is_final": bool, "text": "..."}
    """
    import websockets

    wispr_ws = None
    try:
        # Wait for session config from client
        config_msg = await ws.receive_text()
        config_data = json.loads(config_msg)
        logger.info(f"Session config: {config_data}")

        language = config_data.get("language", "auto")
        # Map "auto" to English default for Wispr (Tamil must be explicit)
        wispr_language = language if language != "auto" else "en"

        # Connect to Wispr Flow with API key in query param
        api_key_encoded = WISPR_API_KEY
        if not api_key_encoded.startswith("Bearer "):
            api_key_encoded = f"Bearer {api_key_encoded}"

        import urllib.parse
        encoded_key = urllib.parse.quote(api_key_encoded)
        wispr_url = f"{WISPR_WS_URL}?api_key={encoded_key}"

        wispr_ws = await websockets.connect(wispr_url)
        logger.info("Connected to Wispr Flow API")

        # Send start/auth message
        start_msg = {
            "type": "start",
            "language": wispr_language,
            "context": {
                "app": {
                    "name": "Vivasayi AI",
                    "type": "ai"
                },
                "dictionary_context": [
                    "Vivasayi", "விவசாயி", "paddy", "ragi", "urad", "neem",
                    "drip irrigation", "NPK", "urea", "vermicompost"
                ]
            }
        }
        await wispr_ws.send(json.dumps(start_msg))
        logger.info(f"Sent start message, language: {wispr_language}")

        # Wait for auth confirmation
        auth_response = await asyncio.wait_for(wispr_ws.recv(), timeout=10.0)
        auth_data = json.loads(auth_response)
        logger.info(f"Auth response: {auth_data}")

        # Notify client that session is ready
        await ws.send_json({
            "type": "session.ready",
            "mode": "wispr",
            "wispr_configured": True,
            "key_status": "configured",
        })

        current_language = language

        # Task to forward Wispr responses to client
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
                            })
                        else:
                            await ws.send_json({
                                "type": "transcription.partial",
                                "text": text,
                                "language": current_language,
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

        # Task to forward client audio to Wispr
        async def client_to_wispr():
            nonlocal current_language
            try:
                while True:
                    message = await ws.receive()
                    if message["type"] == "websocket.receive":
                        if "text" in message and message["text"]:
                            data = json.loads(message["text"])
                            msg_type = data.get("type", "")

                            if msg_type == "audio":
                                # Client sends base64 audio chunks
                                audio_b64 = data.get("audio", "")
                                position = data.get("position", 0)
                                append_msg = {
                                    "type": "append",
                                    "audio": audio_b64,
                                    "position": position,
                                }
                                await wispr_ws.send(json.dumps(append_msg))

                            elif msg_type == "commit":
                                # Client signals end of audio stream
                                total = data.get("total_packets", 0)
                                commit_msg = {
                                    "type": "commit",
                                    "total_packets": total,
                                }
                                await wispr_ws.send(json.dumps(commit_msg))

                            elif msg_type == "process_command":
                                # Generate demo response and persist interaction
                                text = data.get("text", "")
                                lang = data.get("language", current_language)
                                db.log_interaction("user", text, lang, is_demo=False)
                                response = get_demo_response(text, lang)
                                db.log_interaction("assistant", response["text"], response["language"], is_demo=True)
                                await ws.send_json(response)

                            elif msg_type == "language.change":
                                current_language = data.get("language", "auto")
                                await ws.send_json({
                                    "type": "language.changed",
                                    "language": current_language,
                                })
                                # Note: Wispr language change requires new session
                                # For now, just acknowledge

                            elif msg_type == "session.end":
                                break
            except WebSocketDisconnect:
                logger.info("Client disconnected")
            except Exception as e:
                logger.error(f"Client->Wispr error: {e}")

        # Run both tasks concurrently
        await asyncio.gather(
            wispr_to_client(),
            client_to_wispr(),
            return_exceptions=True,
        )

    except Exception as e:
        logger.error(f"Wispr session error: {e}")
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        if wispr_ws:
            await wispr_ws.close()
        logger.info("Wispr session closed")


async def _handle_webspeech_fallback(ws: WebSocket):
    """Handle Web Speech API fallback mode.
    
    In this mode, speech recognition happens entirely in the browser.
    The backend only receives final transcripts and returns demo responses.
    """
    logger.info("Using Web Speech API fallback mode")

    try:
        # Consume initial config
        config_msg = await ws.receive_text()
        logger.info(f"WebSpeech config: {config_msg}")

        # Send ready signal with key configuration status
        await ws.send_json({
            "type": "session.ready",
            "mode": "webspeech",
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
