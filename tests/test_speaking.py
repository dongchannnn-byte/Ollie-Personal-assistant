import unittest
from unittest.mock import Mock, patch

import core.speaking as speaking


class SpeakingTests(unittest.TestCase):
    @patch.object(speaking.Mouth, "_list_available_voices", return_value=[])
    @patch.object(speaking.shutil, "which", return_value="/usr/bin/say")
    @patch.object(speaking.subprocess, "run")
    def test_speak_prints_plain_text_without_prefix(self, mock_run: Mock, _mock_which, _mock_list_voices):
        mouth = speaking.Mouth()

        with patch("builtins.print") as mock_print:
            mouth.speak("Xin chào")

        mock_print.assert_any_call("Xin chào")
        self.assertFalse(any(call.args and call.args[0].startswith("OLLIE:") for call in mock_print.call_args_list))
        mock_run.assert_called()


if __name__ == "__main__":
    unittest.main()
