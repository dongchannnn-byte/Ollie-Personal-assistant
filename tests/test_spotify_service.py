from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from config import Settings
from core.spotify_service import PlaybackAttempt, SpotifyService


def make_settings(**overrides) -> Settings:
    base = dict(
        weather_api_key=None,
        model_name="qwen3:8b",
        ollama_base_url="http://localhost:11434",
        ollama_timeout=180,
        request_timeout=10,
        music_dir=Path("/tmp/music"),
        whisper_model="large-v3-turbo",
        whisper_language="vi",
        whisper_compute_type="int8",
        whisper_device="cpu",
        spotify_client_id=None,
        spotify_client_secret=None,
        spotify_redirect_uri="http://127.0.0.1:8888/callback",
    )
    base.update(overrides)
    return Settings(**base)


class SpotifyServiceTests(unittest.TestCase):
    def test_play_query_opens_search_when_credentials_are_missing(self):
        service = SpotifyService(make_settings())

        with patch.object(service, "_open_url") as mock_open_url:
            message = service.play_query("Sơn Tùng")

        mock_open_url.assert_called_once()
        self.assertIn("Spotify API chưa cấu hình", message)
        self.assertIn("sơn tùng", message.lower())

    def test_play_query_uses_artist_track_search_when_artist_matches(self):
        service = SpotifyService(
            make_settings(
                spotify_client_id="client-id",
                spotify_client_secret="client-secret",
            )
        )
        fake_client = MagicMock()
        fake_client.search.side_effect = [
            {
                "artists": {
                    "items": [
                        {
                            "id": "artist-1",
                            "name": "Sơn Tùng M-TP",
                            "external_urls": {"spotify": "https://open.spotify.com/artist/artist-1"},
                        }
                    ]
                }
            },
            {
                "tracks": {
                    "items": [
                        {
                            "name": "Hãy Trao Cho Anh",
                            "uri": "spotify:track:1",
                            "artists": [{"id": "artist-1", "name": "Sơn Tùng M-TP"}],
                        },
                        {
                            "name": "Lạc Trôi",
                            "uri": "spotify:track:2",
                            "artists": [{"id": "artist-1", "name": "Sơn Tùng M-TP"}],
                        },
                    ]
                }
            },
        ]

        with patch.object(service, "_public_client", return_value=fake_client):
            with patch.object(
                service,
                "_start_playback",
                return_value=PlaybackAttempt(True, device_name="MacBook Air"),
            ):
                message = service.play_query("Sơn Tùng")

        self.assertEqual(
            message,
            "Đang phát danh sách nổi bật của Sơn Tùng M-TP trên Spotify trên MacBook Air.",
        )

    def test_play_query_opens_track_when_artist_match_is_missing(self):
        service = SpotifyService(
            make_settings(
                spotify_client_id="client-id",
                spotify_client_secret="client-secret",
            )
        )
        fake_client = MagicMock()
        def fake_search(**kwargs):
            if kwargs.get("type") == "artist":
                return {"artists": {"items": []}}
            return {
                "tracks": {
                    "items": [
                        {
                            "name": "Chúng Ta Của Tương Lai",
                            "uri": "spotify:track:track-1",
                            "artists": [{"name": "Sơn Tùng M-TP"}],
                            "external_urls": {
                                "spotify": "https://open.spotify.com/track/track-1"
                            },
                        }
                    ]
                }
            }

        fake_client.search.side_effect = fake_search

        with patch.object(service, "_public_client", return_value=fake_client):
            with patch.object(
                service,
                "_start_playback",
                return_value=PlaybackAttempt(False, "spotify_error"),
            ):
                with patch.object(service, "_open_url") as mock_open_url:
                    message = service.play_query("Chúng Ta Của Tương Lai")

        mock_open_url.assert_called_once_with("https://open.spotify.com/track/track-1")
        self.assertEqual(
            message,
            "Đã mở Spotify cho bài Chúng Ta Của Tương Lai của Sơn Tùng M-TP.",
        )

    def test_play_query_prefers_exact_track_over_artist_match(self):
        service = SpotifyService(
            make_settings(
                spotify_client_id="client-id",
                spotify_client_secret="client-secret",
            )
        )
        fake_client = MagicMock()

        def fake_search(**kwargs):
            if kwargs.get("type") == "artist":
                return {
                    "artists": {
                        "items": [
                            {
                                "id": "artist-1",
                                "name": "Hòa Tấu",
                                "external_urls": {"spotify": "https://open.spotify.com/artist/artist-1"},
                            }
                        ]
                    }
                }
            return {
                "tracks": {
                    "items": [
                        {
                            "name": "Em Gái Mưa",
                            "uri": "spotify:track:track-1",
                            "artists": [{"name": "Hương Tràm"}],
                            "external_urls": {
                                "spotify": "https://open.spotify.com/track/track-1"
                            },
                        }
                    ]
                }
            }

        fake_client.search.side_effect = fake_search

        with patch.object(service, "_public_client", return_value=fake_client):
            with patch.object(
                service,
                "_start_playback",
                return_value=PlaybackAttempt(True, device_name="MacBook Air"),
            ):
                message = service.play_query("em gái mưa")

        self.assertEqual(
            message,
            "Đang phát Em Gái Mưa của Hương Tràm trên Spotify trên MacBook Air.",
        )

    def test_play_query_reports_missing_device_for_artist(self):
        service = SpotifyService(
            make_settings(
                spotify_client_id="client-id",
                spotify_client_secret="client-secret",
            )
        )
        fake_client = MagicMock()
        fake_client.search.side_effect = [
            {
                "artists": {
                    "items": [
                        {
                            "id": "artist-1",
                            "name": "Sơn Tùng M-TP",
                            "external_urls": {"spotify": "https://open.spotify.com/artist/artist-1"},
                        }
                    ]
                }
            },
            {
                "tracks": {
                    "items": [
                        {
                            "name": "Hãy Trao Cho Anh",
                            "uri": "spotify:track:1",
                            "artists": [{"id": "artist-1", "name": "Sơn Tùng M-TP"}],
                        }
                    ]
                }
            },
        ]

        with patch.object(service, "_public_client", return_value=fake_client):
            with patch.object(
                service,
                "_start_playback",
                return_value=PlaybackAttempt(False, "no_device"),
            ):
                with patch.object(service, "_open_url") as mock_open_url:
                    message = service.play_query("Sơn Tùng")

        mock_open_url.assert_called_once_with("https://open.spotify.com/artist/artist-1")
        self.assertIn("tạo thiết bị phát", message)

    def test_runtime_status_reports_missing_device_after_auth(self):
        service = SpotifyService(
            make_settings(
                spotify_client_id="client-id",
                spotify_client_secret="client-secret",
            )
        )
        fake_private_client = MagicMock()
        fake_private_client.devices.return_value = {"devices": []}

        with patch.object(service, "_public_client", return_value=MagicMock()):
            with patch.object(service, "_private_client", return_value=fake_private_client):
                status = service.get_runtime_status()

        self.assertTrue(status["public_api_ready"])
        self.assertTrue(status["private_api_ready"])
        self.assertEqual(status["device_count"], 0)
        self.assertEqual(status["note"], "no_active_device")


if __name__ == "__main__":
    unittest.main()
