import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_key


class TestKeyScriptTests(unittest.TestCase):
    @patch("test_key.get_settings")
    @patch("test_key.Brain")
    def test_main_calls_ollama_with_selected_model(self, mock_brain_class, mock_get_settings):
        mock_get_settings.return_value = SimpleNamespace(
            ollama_base_url="http://localhost:11434",
            model_name="qwen3:8b",
            ollama_timeout=120,
        )
        mock_brain = mock_brain_class.return_value
        mock_brain.think.return_value = "Xin chào"

        exit_code = test_key.main()

        self.assertEqual(exit_code, 0)
        mock_brain_class.assert_called_once_with(
            base_url="http://localhost:11434",
            model_name="qwen3:8b",
            timeout=120,
        )
        mock_brain.think.assert_called_once()

    @patch("test_key.get_settings")
    @patch("test_key.Brain")
    def test_main_reports_ollama_failure(self, mock_brain_class, mock_get_settings):
        mock_get_settings.return_value = SimpleNamespace(
            ollama_base_url="http://localhost:11434",
            model_name="qwen3:8b",
            ollama_timeout=120,
        )
        mock_brain_class.return_value.think.return_value = "Không kết nối được tới Ollama. Hãy kiểm tra Ollama đã chạy chưa."

        self.assertEqual(test_key.main(), 1)


if __name__ == "__main__":
    unittest.main()
