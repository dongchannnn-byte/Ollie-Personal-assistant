import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.skills import Skills


class SkillsTests(unittest.TestCase):
    def build_settings(self, music_dir: Path, weather_api_key: str | None = "demo-key"):
        return SimpleNamespace(
            music_dir=music_dir,
            weather_api_key=weather_api_key,
            request_timeout=7,
            spotify_client_id=None,
            spotify_client_secret=None,
            spotify_redirect_uri="http://127.0.0.1:8888/callback",
        )

    def test_get_weather_requires_key(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir), weather_api_key=None))
            self.assertEqual(
                skills.get_weather("Hanoi"),
                "Bạn chưa cấu hình WEATHER_API_KEY trong file .env.",
            )

    @patch("core.skills.requests.get")
    def test_get_weather_formats_response(self, mock_get: Mock):
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "nắng đẹp"}],
            "main": {"temp": 31, "humidity": 65},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            message = skills.get_weather("Hanoi")

        self.assertIn("Thời tiết tại Hanoi hiện tại đang nắng đẹp", message)
        self.assertIn("31 độ C", message)
        self.assertIn("65%", message)
        mock_get.assert_called_once()

    @patch("core.skills.requests.get")
    def test_get_weather_maps_dong_nai_to_bien_hoa(self, mock_get: Mock):
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "nhiều mây"}],
            "main": {"temp": 29, "humidity": 72},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            message = skills.get_weather("Đồng Nai")

        self.assertIn("Thời tiết tại Đồng Nai hiện tại đang nhiều mây", message)
        args, kwargs = mock_get.call_args
        self.assertEqual(kwargs["params"]["q"], "Bien Hoa")

    @patch("core.skills.pygame.mixer.get_init", return_value=False)
    def test_play_music_requires_initialized_audio(self, _mock_get_init: Mock):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            self.assertEqual(
                skills.play_music(),
                "Hệ thống âm thanh chưa được khởi tạo.",
            )

    @patch("core.skills.pygame.mixer.get_init", return_value=True)
    def test_play_music_reports_empty_library(self, _mock_get_init: Mock):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            self.assertEqual(
                skills.play_music(),
                "Trong thư mục chưa có bài hát nào.",
            )
            self.assertFalse(skills.music_active)

    @patch("core.skills.pygame.mixer.get_init", return_value=True)
    def test_play_music_rejects_invalid_index(self, _mock_get_init: Mock):
        with tempfile.TemporaryDirectory() as tmpdir:
            music_dir = Path(tmpdir)
            (music_dir / "Bai_Hat_1.mp3").write_bytes(b"demo")
            skills = Skills(self.build_settings(music_dir))

            self.assertEqual(
                skills.play_music(song_index=2),
                "Chỉ có 1 bài hát, vui lòng chọn lại.",
            )

    def test_play_music_uses_spotify_query_when_present(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            with patch.object(skills.spotify, "play_query", return_value="spotify-ok") as mock_play:
                skills.spotify.last_playback_started = True
                self.assertEqual(skills.play_music(query="sơn tùng"), "spotify-ok")
                mock_play.assert_called_once_with("sơn tùng")
                self.assertTrue(skills.music_active)

    @patch("core.skills.pygame.mixer.music.get_busy", return_value=False)
    @patch("core.skills.pygame.mixer.get_init", return_value=False)
    def test_stop_music_clears_music_state(self, _mock_get_init: Mock, _mock_get_busy: Mock):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            skills.spotify.last_playback_started = True
            self.assertTrue(skills.music_active)
            self.assertEqual(skills.stop_music(), "Đã tắt nhạc.")
            self.assertFalse(skills.music_active)

    @patch("core.skills.requests.get")
    def test_get_weather_resolves_binh_phuoc_province(self, mock_get: Mock):
        """Test that Bình Phước province is resolved correctly for weather API"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "âm u"}],
            "main": {"temp": 28, "humidity": 78},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            message = skills.get_weather("Bình Phước")

        self.assertIn("Thời tiết tại Bình Phước hiện tại đang âm u", message)
        args, kwargs = mock_get.call_args
        # Should be mapped to "Dong Xoai" (capital city) which OpenWeatherMap recognizes
        self.assertEqual(kwargs["params"]["q"], "Dong Xoai")

    @patch("core.skills.requests.get")
    def test_get_weather_resolves_dong_xoai_city(self, mock_get: Mock):
        """Test that Đồng Xoài city name also resolves to correct API call"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "nắng"}],
            "main": {"temp": 30, "humidity": 65},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            message = skills.get_weather("Đồng Xoài")

        self.assertIn("Thời tiết tại Đồng Xoài hiện tại đang nắng", message)
        args, kwargs = mock_get.call_args
        # Both province and city should map to the same API call
        self.assertEqual(kwargs["params"]["q"], "Dong Xoai")

    @patch("core.skills.requests.get")
    def test_get_weather_handles_all_vietnamese_provinces(self, mock_get: Mock):
        """Test that accent-insensitive matching works for provinces"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "mưa"}],
            "main": {"temp": 26, "humidity": 80},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            # Test with various province names
            provinces = ["Bình Phước", "Gia Lai", "Thừa Thiên Huế", "Kiên Giang"]
            for province in provinces:
                message = skills.get_weather(province)
                self.assertIn(f"Thời tiết tại {province}", message)

    @patch("core.skills.requests.get")
    def test_get_weather_maps_northern_provinces(self, mock_get: Mock):
        """Test northern provinces mapping"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "cod": 200,
            "weather": [{"description": "lạnh"}],
            "main": {"temp": 15, "humidity": 70},
        }
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as tmpdir:
            skills = Skills(self.build_settings(Path(tmpdir)))
            # Test northern provinces
            result = skills.get_weather("Hà Giang")
            self.assertIn("Hà Giang", result)
            args, kwargs = mock_get.call_args
            self.assertEqual(kwargs["params"]["q"], "Ha Giang")


if __name__ == "__main__":
    unittest.main()
