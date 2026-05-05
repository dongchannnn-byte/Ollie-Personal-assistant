import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.assistant_service import OllieAssistant


class FakeMouth:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)


class FakeBrain:
    def think(self, text):
        return f"AI:{text}"


class FakeSkills:
    def __init__(self):
        self.stopped = False
        self.music_active = False

    def _scan_music(self):
        return []

    def stop_music(self):
        self.stopped = True
        self.music_active = False
        return "Đã tắt nhạc."

    def play_music(self, song_index=None, query=None):
        self.music_active = True
        return f"Đang phát: index={song_index}, query={query}"

    def get_weather(self, city):
        return f"Thời tiết tại {city}"


class AssistantServiceTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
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
        self.mouth = FakeMouth()
        self.skills = FakeSkills()

    def build_assistant(self):
        return OllieAssistant(
            self.settings,
            brain=FakeBrain(),
            skills=self.skills,
            mouth=self.mouth,
        )

    def test_process_chat_uses_brain(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("xin chao")
        self.assertEqual(reply.reply_text, "AI:xin chao")
        self.assertEqual(reply.intent, "chat")

    @patch("core.assistant_service.pygame.mixer.get_init", return_value=True)
    def test_process_play_music_uses_skills(self, _mock_get_init):
        assistant = self.build_assistant()
        reply = assistant.process_text("bật nhạc bài 3")
        self.assertEqual(reply.reply_text, "Đang phát: index=3, query=None")
        self.assertEqual(reply.intent, "play_music")
        self.assertTrue(reply.music_active)

    def test_process_play_music_artist_uses_query(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("bật nhạc sơn tùng")
        self.assertEqual(reply.reply_text, "Đang phát: index=None, query=sơn tùng")
        self.assertTrue(reply.music_active)

    def test_process_exit_returns_should_exit(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("tạm biệt")
        self.assertTrue(reply.should_exit)
        self.assertIsNone(reply.status_text)
        self.assertFalse(reply.music_active)

    def test_process_help_returns_capabilities_overview(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("bạn làm được gì?")

        self.assertEqual(reply.intent, "help")
        self.assertTrue(reply.reply_text.startswith("OLLIE có thể làm:"))
        self.assertIn("- Kiểm tra trạng thái hệ thống.", reply.reply_text)
        self.assertEqual(reply.status_text, reply.reply_text)

    def test_process_test_mic_reports_available_microphone(self):
        assistant = self.build_assistant()
        assistant.skills.music_active = False

        with patch.object(
            assistant,
            "_build_ear",
            return_value=SimpleNamespace(
                is_available=True,
                startup_message="Đang dùng microphone mặc định.",
                error_message=None,
            ),
        ):
            reply = assistant.process_text("test mic")

        self.assertEqual(reply.intent, "test_mic")
        self.assertIn("Kiểm tra microphone: OK", reply.reply_text)

    def test_process_test_speaker_plays_sample_and_reports_ok(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("test loa")

        self.assertEqual(reply.intent, "test_speaker")
        self.assertEqual(reply.reply_text, "Kiểm tra loa: OK - Tôi đã phát âm thanh thử nghiệm.")
        self.assertEqual(self.mouth.spoken[-1], "Đây là âm thanh thử nghiệm từ OLLIE.")

    @patch("core.assistant_service.collect_runtime_diagnostics")
    def test_process_test_ollama_reports_status(self, mock_collect_runtime_diagnostics):
        mock_collect_runtime_diagnostics.return_value = {
            "ollama_ready": False,
            "ollama_message": "Không kết nối được Ollama tại http://localhost:11434.",
        }

        assistant = self.build_assistant()
        reply = assistant.process_text("kiểm tra ollama")

        self.assertEqual(reply.intent, "test_ollama")
        self.assertTrue(reply.reply_text.startswith("Kiểm tra Ollama: FAIL"))
        mock_collect_runtime_diagnostics.assert_called_once_with(self.settings)

    def test_process_stop_music_clears_music_state(self):
        assistant = self.build_assistant()
        assistant.process_text("bật nhạc bài 1")
        reply = assistant.process_text("dừng nhạc")
        self.assertEqual(reply.reply_text, "Đã tắt nhạc.")
        self.assertFalse(reply.music_active)

    def test_process_status_returns_overview(self):
        assistant = self.build_assistant()
        reply = assistant.process_text("kiểm tra trạng thái hệ thống")

        self.assertEqual(reply.intent, "status")
        self.assertTrue(reply.reply_text.startswith("Trạng thái hệ thống:"))
        self.assertIn("- Ollama: http://localhost:11434", reply.reply_text)
        self.assertIn("- Music: 0 files", reply.reply_text)
        self.assertEqual(reply.status_text, reply.reply_text)

    def test_process_can_speak_reply(self):
        assistant = self.build_assistant()
        assistant.process_text("thời tiết tại hà nội", speak_response=True)
        self.assertEqual(self.mouth.spoken[-1], "Thời tiết tại Hà Nội")


if __name__ == "__main__":
    unittest.main()
