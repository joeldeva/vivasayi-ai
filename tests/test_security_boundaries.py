import base64
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app import main  # noqa: E402


class TestSpeechSecurityBoundaries(unittest.TestCase):
    def test_browser_websocket_origins_follow_cors_policy(self):
        self.assertTrue(main.is_allowed_websocket_origin(None))
        self.assertTrue(main.is_allowed_websocket_origin("http://localhost:5173"))
        self.assertTrue(main.is_allowed_websocket_origin("https://vivasayi-ai-production.up.railway.app"))
        self.assertFalse(main.is_allowed_websocket_origin("https://attacker.example"))
        self.assertFalse(main.is_allowed_websocket_origin("null"))

    def test_audio_chunk_decoder_rejects_invalid_and_oversized_payloads(self):
        payload = b"\x00\x01" * 100
        self.assertEqual(main.decode_audio_chunk(base64.b64encode(payload).decode()), payload)
        with self.assertRaisesRegex(ValueError, "valid base64"):
            main.decode_audio_chunk("not@@base64")
        with patch.object(main, "MAX_AUDIO_CHUNK_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "too large"):
                main.decode_audio_chunk(base64.b64encode(b"12345").decode())

    def test_command_text_is_bounded_and_typed(self):
        self.assertEqual(main.normalized_command_text("  show weather  "), "show weather")
        with self.assertRaisesRegex(ValueError, "must be a string"):
            main.normalized_command_text({"command": "show weather"})
        with patch.object(main, "MAX_COMMAND_CHARS", 4):
            with self.assertRaisesRegex(ValueError, "too long"):
                main.normalized_command_text("12345")


if __name__ == "__main__":
    unittest.main()
