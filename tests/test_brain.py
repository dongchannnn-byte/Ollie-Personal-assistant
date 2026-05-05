import unittest

from core.brain import Brain


class BrainErrorHandlingTests(unittest.TestCase):
    def build_brain(self):
        brain = Brain.__new__(Brain)
        brain.base_url = "http://localhost:11434"
        brain.model_name = "qwen3:8b"
        brain.timeout = 120
        return brain

    def test_formats_model_missing_error(self):
        brain = self.build_brain()
        message = brain._format_error_message(Exception("model not found"))
        self.assertIn("qwen3:8b", message)

    def test_formats_connection_error(self):
        brain = self.build_brain()
        message = brain._format_error_message(Exception("connection refused"))
        self.assertIn("Ollama", message)

    def test_formats_timeout_error(self):
        brain = self.build_brain()
        message = brain._format_error_message(Exception("request timed out"))
        self.assertIn("phản hồi quá lâu", message)

    def test_sanitizes_emoji_from_response_text(self):
        brain = self.build_brain()
        message = brain._sanitize_response_text("À, vậy à! 😊   Mình sẵn sàng hỗ trợ! ✨")
        self.assertEqual(message, "À, vậy à! Mình sẵn sàng hỗ trợ!")


if __name__ == "__main__":
    unittest.main()
