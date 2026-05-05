import unittest

from core.commands import (
    extract_city,
    extract_music_query,
    extract_song_index,
    parse_rule_command,
)


class CommandParsingTests(unittest.TestCase):
    def test_extract_song_index_from_music_command(self):
        self.assertEqual(extract_song_index("bat nhac bai 3"), 3)

    def test_extract_song_index_returns_none_when_missing(self):
        self.assertIsNone(extract_song_index("bat nhac di"))

    def test_extract_music_query_from_artist_request(self):
        self.assertEqual(extract_music_query("bật nhạc sơn tùng nhé"), "sơn tùng")

    def test_extract_music_query_accepts_accentless_text(self):
        self.assertEqual(extract_music_query("bat nhac son tung nha"), "son tung")

    def test_extract_music_query_strips_polite_tail(self):
        self.assertEqual(extract_music_query("bật nhạc sơn tùng cho tôi"), "sơn tùng")

    def test_extract_city_from_weather_phrase(self):
        self.assertEqual(extract_city("thời tiết ở hà nội"), "Hà Nội")

    def test_extract_city_accepts_accentless_text(self):
        self.assertEqual(extract_city("thoi tiet tai da nang hom nay"), "Đà Nẵng")

    def test_extract_city_normalizes_dong_nai(self):
        self.assertEqual(extract_city("thời tiết ở đồng nai"), "Đồng Nai")

    def test_extract_city_defaults_to_hanoi(self):
        self.assertEqual(extract_city("thời tiết hôm nay"), "Hanoi")

    def test_parse_play_music_command_with_index(self):
        self.assertEqual(
            parse_rule_command("Bật nhạc bài 2"),
            {"intent": "play_music", "song_index": 2, "query": None},
        )

    def test_parse_play_music_command_with_artist(self):
        self.assertEqual(
            parse_rule_command("Bật nhạc Sơn Tùng"),
            {"intent": "play_music", "song_index": None, "query": "sơn tùng"},
        )

    def test_parse_play_music_command_strips_bai_hat_prefix(self):
        self.assertEqual(
            parse_rule_command("Mở bài hát em gái mưa cho tôi"),
            {"intent": "play_music", "song_index": None, "query": "em gái mưa"},
        )

    def test_parse_play_music_command_without_accents(self):
        self.assertEqual(
            parse_rule_command("Bat nhac Son Tung"),
            {"intent": "play_music", "song_index": None, "query": "son tung"},
        )

    def test_parse_help_command(self):
        self.assertEqual(
            parse_rule_command("Bạn làm được gì?"),
            {"intent": "help"},
        )

    def test_parse_mic_test_command(self):
        self.assertEqual(
            parse_rule_command("Kiểm tra mic"),
            {"intent": "test_mic"},
        )

    def test_parse_speaker_test_command(self):
        self.assertEqual(
            parse_rule_command("Test speaker"),
            {"intent": "test_speaker"},
        )

    def test_parse_ollama_test_command(self):
        self.assertEqual(
            parse_rule_command("Kiểm tra ollama"),
            {"intent": "test_ollama"},
        )

    def test_parse_stop_music_command(self):
        self.assertEqual(
            parse_rule_command("Ngừng nhạc nhé"),
            {"intent": "stop_music"},
        )

    def test_parse_stop_music_command_without_accents(self):
        self.assertEqual(
            parse_rule_command("Dung nhac nhe"),
            {"intent": "stop_music"},
        )

    def test_parse_status_command(self):
        self.assertEqual(
            parse_rule_command("Kiểm tra trạng thái hệ thống"),
            {"intent": "status"},
        )

    def test_parse_weather_command(self):
        self.assertEqual(
            parse_rule_command("Thời tiết tại đà nẵng thế nào"),
            {"intent": "weather", "city": "Đà Nẵng"},
        )

    def test_parse_weather_command_without_accents(self):
        self.assertEqual(
            parse_rule_command("Thoi tiet tai da nang the nao"),
            {"intent": "weather", "city": "Đà Nẵng"},
        )

    def test_parse_weather_command_for_dong_nai(self):
        self.assertEqual(
            parse_rule_command("Thời tiết ở Đồng Nai hôm nay"),
            {"intent": "weather", "city": "Đồng Nai"},
        )

    def test_parse_unknown_command_returns_none(self):
        self.assertIsNone(parse_rule_command("kể cho mình một câu chuyện"))


if __name__ == "__main__":
    unittest.main()
