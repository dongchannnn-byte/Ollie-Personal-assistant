import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_collect_runtime_diagnostics_handles_missing_pyaudio(self):
        settings = SimpleNamespace(
            weather_api_key="weather",
            model_name="qwen3:8b",
            ollama_base_url="http://localhost:11434",
            ollama_timeout=120,
            request_timeout=10,
            whisper_model="large-v3-turbo",
            whisper_language="vi",
            whisper_compute_type="int8",
            whisper_device="cpu",
            spotify_client_id=None,
            spotify_client_secret=None,
            spotify_redirect_uri="http://127.0.0.1:8888/callback",
            music_dir="/tmp/music",
        )

        with patch.object(diagnostics, "pyaudio", None), patch.object(
            diagnostics, "Ear", return_value=SimpleNamespace(
                is_available=False,
                startup_message=None,
                error_message="Không thể khởi tạo microphone mặc định.",
            )
        ), patch.object(
            diagnostics,
            "get_transcriber",
            return_value=SimpleNamespace(is_available=False, describe=lambda: "fallback"),
        ), patch.object(
            diagnostics,
            "SpotifyService",
            return_value=SimpleNamespace(
                get_runtime_status=lambda: {
                    "search_ready": False,
                    "playback_ready": False,
                    "public_api_ready": False,
                    "private_api_ready": False,
                    "device_count": 0,
                    "device_names": "none",
                    "note": "missing_credentials",
                }
            ),
        ), patch.object(
            diagnostics,
            "_check_ollama",
            return_value=(False, "offline", "none"),
        ):
            report = diagnostics.collect_runtime_diagnostics(settings)

        self.assertFalse(report["pyaudio_available"])
        self.assertFalse(report["music_output_ready"])
        self.assertEqual(report["music_output_message"], "PyAudio chưa được cài đặt.")
        self.assertEqual(report["ollama_message"], "offline")
        self.assertEqual(report["spotify_note"], "missing_credentials")


if __name__ == "__main__":
    unittest.main()
