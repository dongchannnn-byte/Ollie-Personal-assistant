import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import hearing
from core.hearing import Ear


class HearingTests(unittest.TestCase):
    @patch("core.hearing.get_settings")
    @patch("core.hearing.get_transcriber")
    @patch("core.hearing.sr.Microphone")
    def test_ear_uses_default_microphone(self, mock_microphone, mock_get_transcriber, mock_get_settings):
        mock_get_settings.return_value = SimpleNamespace()
        mock_get_transcriber.return_value = SimpleNamespace(
            describe=lambda: "faster-whisper (large-v3-turbo)"
        )

        ear = Ear()

        self.assertTrue(ear.is_available)
        self.assertIn("faster-whisper", ear.startup_message)
        self.assertEqual(ear.selected_device_name, "Default Microphone")
        mock_microphone.assert_called_once_with()

    @patch("core.hearing.get_settings")
    @patch("core.hearing.sr.Microphone", side_effect=OSError("No Default Input Device Available"))
    def test_ear_marks_default_microphone_unavailable(self, _mock_microphone, mock_get_settings):
        mock_get_settings.return_value = SimpleNamespace()
        ear = Ear()

        self.assertFalse(ear.is_available)
        self.assertIsNone(ear.microphone)
        self.assertEqual(ear.error_message, "Không thể khởi tạo microphone mặc định.")

    def test_ear_marks_speechrecognition_missing(self):
        with patch.object(hearing, "sr", None):
            ear = Ear()

        self.assertFalse(ear.is_available)
        self.assertEqual(
            ear.error_message,
            "Thiếu thư viện SpeechRecognition nên không thể dùng microphone.",
        )


if __name__ == "__main__":
    unittest.main()
