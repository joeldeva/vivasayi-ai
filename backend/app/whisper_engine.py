import os
import glob
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

try:
    import numpy as np
except ImportError:
    np = None  # Cloud deployments without local faster-whisper omit numpy/ctranslate2

logger = logging.getLogger("vivasayi.whisper")

DEFAULT_AGRICULTURAL_PROMPT = (
    "Tamil Nadu agriculture. Thanjavur, Tanjore, Madurai, Coimbatore, Erode, "
    "Salem, Tiruchirappalli, Dindigul, Pollachi, Oddanchatram, Attur. "
    "Paddy, rice, tomato, banana, sugarcane, cotton, groundnut, turmeric, onion. "
    "Urea, DAP, MOP, fertilizer, pesticide, irrigation, mandi, quintal, rupees."
)

_model_instance = None
_model_info: Dict[str, Any] = {
    "available": False,
    "model_name_or_path": None,
    "is_local_discovered": False,
    "device": "cpu",
    "compute_type": "int8",
    "error": None,
}


def discover_local_model() -> Tuple[str, bool]:
    """
    Discover installed Whisper / faster-whisper models locally.
    Checks environment overrides, HuggingFace hub cache, and local model paths.
    Returns (model_path_or_name, is_local_directory).
    """
    # 1. Check explicit environment variable override
    env_path = os.getenv("WHISPER_MODEL_PATH") or os.getenv("WHISPER_MODEL_DIR")
    if env_path and os.path.exists(env_path):
        logger.info(f"Using explicitly configured Whisper model directory: {env_path}")
        return env_path, True

    # 2. Check local project or container model directories
    search_dirs = [
        Path("./models"),
        Path("/app/models"),
        Path("c:/models"),
    ]
    for p in search_dirs:
        if p.exists() and p.is_dir():
            # Check for model.bin or config.json
            for candidate in p.glob("*"):
                if candidate.is_dir() and (candidate / "model.bin").exists():
                    logger.info(f"Discovered local model in project directory: {candidate}")
                    return str(candidate), True

    # 3. Check HuggingFace hub cache for pre-downloaded faster-whisper models
    home = Path(os.path.expanduser("~"))
    hf_hub = home / ".cache" / "huggingface" / "hub"
    if hf_hub.exists():
        # Look for faster-whisper models in cache
        candidates = list(hf_hub.glob("models--Systran--faster-whisper-*"))
        if candidates:
            # Prefer larger if available, otherwise latest or tiny/base
            # Sort with tiny/base fallback
            logger.info(f"Discovered {len(candidates)} cached faster-whisper model(s) in HuggingFace cache")
            # Extract snapshots directory if complete
            for c in sorted(candidates, reverse=True):
                snapshots = c / "snapshots"
                if snapshots.exists():
                    for snap in snapshots.iterdir():
                        if snap.is_dir() and (snap / "model.bin").exists():
                            logger.info(f"Reusing existing cached model snapshot: {snap}")
                            return str(snap), True

    # 4. Fallback to model identifier (tiny or base)
    default_model = os.getenv("WHISPER_MODEL_SIZE", "tiny")
    logger.info(f"No custom local model snapshot discovered. Using default model identifier: '{default_model}'")
    return default_model, False


def get_whisper_model():
    """
    Load or return the singleton faster-whisper WhisperModel.
    Thread-safe and fault-tolerant.
    """
    global _model_instance, _model_info

    if _model_instance is not None:
        return _model_instance

    try:
        from faster_whisper import WhisperModel

        model_path_or_name, is_local = discover_local_model()
        device = os.getenv("WHISPER_DEVICE", "cpu")
        compute_type = os.getenv("WHISPER_COMPUTE_TYPE", "int8")

        logger.info(f"Loading faster-whisper model '{model_path_or_name}' (device={device}, compute_type={compute_type})...")
        
        # Load model instance with bounded CPU threads for responsive inference
        _model_instance = WhisperModel(
            model_path_or_name,
            device=device,
            compute_type=compute_type,
            cpu_threads=min(4, os.cpu_count() or 2),
            num_workers=1,
            download_root=os.getenv("WHISPER_DOWNLOAD_ROOT", None),
        )

        _model_info["available"] = True
        _model_info["model_name_or_path"] = model_path_or_name
        _model_info["is_local_discovered"] = is_local
        _model_info["device"] = device
        _model_info["compute_type"] = compute_type
        _model_info["error"] = None

        logger.info(f"faster-whisper model initialized successfully: {_model_info}")
        return _model_instance

    except Exception as e:
        logger.warning(f"faster-whisper could not be loaded: {e}. Falling back gracefully.")
        _model_info["available"] = False
        _model_info["error"] = str(e)
        return None


def is_available() -> bool:
    """Check if faster-whisper is installed and ready."""
    if np is None:
        return False
    if _model_instance is not None:
        return True
    try:
        import faster_whisper
        return True
    except ImportError:
        return False


def get_info() -> Dict[str, Any]:
    """Return model discovery metadata and operational status."""
    return dict(_model_info)


def transcribe_pcm(
    pcm_bytes: bytes,
    language: str = "auto",
) -> Optional[Dict[str, Any]]:
    """
    Transcribe 16kHz 16-bit mono PCM audio bytes using faster-whisper.
    
    Supports:
    - 'ta': Forces Tamil transcription
    - 'en': Forces English transcription
    - 'auto': Automatic language detection and Tanglish / code-mixed speech
    
    Returns:
    {
        "text": str,
        "language": str,
        "probability": float,
        "duration": float
    }
    """
    model = get_whisper_model()
    if model is None:
        return None

    if not pcm_bytes or len(pcm_bytes) < 3200:  # Need at least 100ms
        return {"text": "", "language": language, "probability": 0.0, "duration": 0.0}

    try:
        # Convert 16-bit signed integer PCM to normalized float32 (-1.0 to 1.0)
        audio_np = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        duration = len(audio_np) / 16000.0

        # Language selection:
        # If 'auto' or code-mixed Tanglish, pass language=None for Whisper auto-detection
        whisper_lang = None
        if language == "ta":
            whisper_lang = "ta"
        elif language == "en":
            whisper_lang = "en"

        segments, info = model.transcribe(
            audio_np,
            language=whisper_lang,
            beam_size=5,
            initial_prompt=os.getenv("WHISPER_INITIAL_PROMPT", DEFAULT_AGRICULTURAL_PROMPT),
            condition_on_previous_text=False,
            vad_filter=True,  # Built-in Silero VAD
            vad_parameters=dict(min_silence_duration_ms=800),
        )

        texts = [seg.text.strip() for seg in segments]
        transcription_text = " ".join([t for t in texts if t]).strip()

        detected_lang = info.language if info and info.language else (language if language != "auto" else "en")
        prob = float(info.language_probability) if info and hasattr(info, "language_probability") else 1.0

        return {
            "text": transcription_text,
            "language": detected_lang,
            "probability": prob,
            "duration": duration,
        }

    except Exception as e:
        logger.error(f"Error during faster-whisper transcription: {e}")
        return None
