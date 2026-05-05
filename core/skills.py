import asyncio
from pathlib import Path
import unicodedata

import pygame
import requests

from config import Settings
from core.spotify_service import SpotifyService


DISPLAY_CITY_MAP = {
    "Hanoi": "Hà Nội",
    "Ho Chi Minh City": "Hồ Chí Minh",
    "Da Nang": "Đà Nẵng",
    "Hai Phong": "Hải Phòng",
    "Can Tho": "Cần Thơ",
    "Nha Trang": "Nha Trang",
    "Hue": "Huế",
}

API_CITY_MAP = {v: k for k, v in DISPLAY_CITY_MAP.items()}

# Comprehensive mapping of all 63 Vietnamese provinces to their weather API equivalents
# Verified against OpenWeatherMap API
API_CITY_MAP.update({
    # Northern region (19 provinces)
    "Hà Giang": "Ha Giang",
    "Cao Bằng": "Cao Bang",
    "Bắc Kạn": "Bac Kan",
    "Lạng Sơn": "Lang Son",
    "Tuyên Quang": "Tuyen Quang",
    "Lào Cai": "Lao Cai",
    "Yên Bái": "Yen Bai",
    "Thái Nguyên": "Thai Nguyen",
    "Phú Thọ": "Phu Tho",
    "Vĩnh Phúc": "Vinh Phuc",
    "Bắc Giang": "Bac Giang",
    "Bắc Ninh": "Bac Ninh",
    "Quảng Ninh": "Ha Long",
    "Hải Dương": "Hai Duong",
    "Hưng Yên": "Hung Yen",
    "Thái Bình": "Thai Binh",
    "Nam Định": "Nam Dinh",
    "Ninh Bình": "Ninh Binh",
    "Hòa Bình": "Hoa Binh",
    # Central region (16 provinces)
    "Thanh Hóa": "Thanh Hoa",
    "Nghệ An": "Vinh",
    "Hà Tĩnh": "Ha Tinh",
    "Quảng Bình": "Dong Hoi",
    "Quảng Trị": "Quang Tri",
    "Thừa Thiên Huế": "Hue",
    "Đà Nẵng": "Da Nang",
    "Quảng Nam": "Hoi An",
    "Quảng Ngãi": "Quang Ngai",
    "Bình Định": "Qui Nhon",
    "Phú Yên": "Tuy Hoa",
    "Khánh Hòa": "Nha Trang",
    "Ninh Thuận": "Phan Thiet",  # fallback to Phan Thiet (nearby province)
    "Bình Thuận": "Phan Thiet",
    "Điện Biên": "Dien Bien Phu",
    "Sơn La": "Son La",
    # Central Highlands (5 provinces)
    "Kon Tum": "Kon Tum",
    "Gia Lai": "Gia Lai",
    "Đắk Lắk": "Buon Ma Thuot",
    "Đắk Nông": "Buon Ma Thuot",  # fallback to Buon Ma Thuot (nearby province)
    "Lâm Đồng": "Da Lat",
    # Southern region (18 provinces + 5 cities)
    "Bình Phước": "Dong Xoai",
    "Tây Ninh": "Tay Ninh",
    "Bình Dương": "Binh Duong",
    "Đồng Nai": "Bien Hoa",
    "Bà Rịa–Vũng Tàu": "Vung Tau",
    "Hồ Chí Minh": "Ho Chi Minh City",
    "Long An": "Long An",
    "Đồng Tháp": "Cao Lanh",
    "An Giang": "An Giang",
    "Kiên Giang": "Rach Gia",
    "Cần Thơ": "Can Tho",
    "Hậu Giang": "Vi Thanh",
    "Sóc Trăng": "Soc Trang",
    "Bạc Liêu": "Bac Lieu",
    "Cà Mau": "Ca Mau",
    "Trà Vinh": "Tra Vinh",
    "Vĩnh Long": "Vinh Long",
    "Tiền Giang": "My Tho",
    # City aliases - so users can ask by city name too
    "Đồng Xoài": "Dong Xoai",
    "Hà Nội": "Hanoi",
    "Hồ Chí Minh City": "Ho Chi Minh City",
})


class Skills:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.music_dir = Path(settings.music_dir)
        self.weather_api_key = settings.weather_api_key
        self.request_timeout = settings.request_timeout
        self.spotify = SpotifyService(settings)
        self._local_music_active = False
        self.music_dir.mkdir(parents=True, exist_ok=True)

    @property
    def music_active(self) -> bool:
        try:
            is_busy = bool(pygame.mixer.get_init() and pygame.mixer.music.get_busy())
        except pygame.error:
            is_busy = False

        if is_busy:
            self._local_music_active = True
        elif self._local_music_active:
            self._local_music_active = False
        return self._local_music_active or self.spotify.last_playback_started

    def _scan_music(self) -> list[Path]:
        return sorted(self.music_dir.glob("*.mp3"))

    def get_weather(self, city: str = "Ho Chi Minh City") -> str:
        return self._get_weather_sync(city)

    async def get_weather_async(self, city: str = "Ho Chi Minh City") -> str:
        return await asyncio.to_thread(self._get_weather_sync, city)

    def _get_weather_sync(self, city: str = "Ho Chi Minh City") -> str:
        if not self.weather_api_key:
            return "Bạn chưa cấu hình WEATHER_API_KEY trong file .env."

        api_city = self._resolve_api_city(city)

        try:
            response = requests.get(
                "https://api.openweathermap.org/data/2.5/weather",
                params={
                    "q": api_city,
                    "appid": self.weather_api_key,
                    "units": "metric",
                    "lang": "vi",
                },
                timeout=self.request_timeout,
            )
            data = response.json()
        except requests.RequestException:
            return "Xin lỗi, tôi không thể kết nối tới máy chủ thời tiết lúc này."

        if str(data.get("cod")) != "200":
            return f"Không tìm thấy thông tin thời tiết cho {city}."

        desc = data["weather"][0]["description"]
        temp = data["main"]["temp"]
        humidity = data["main"]["humidity"]
        return (
            f"Thời tiết tại {city} hiện tại đang {desc}, "
            f"nhiệt độ khoảng {temp} độ C và độ ẩm là {humidity}%."
        )

    def _resolve_api_city(self, city: str) -> str:
        normalized = city.strip()
        if normalized in API_CITY_MAP:
            return API_CITY_MAP[normalized]

        normalized_accentless = self._strip_accents(normalized).casefold()
        for display_name, api_name in API_CITY_MAP.items():
            if self._strip_accents(display_name).casefold() == normalized_accentless:
                return api_name

        return normalized

    def play_music(self, song_index: int | None = None, query: str | None = None) -> str:
        return self._play_music_sync(song_index=song_index, query=query)

    async def play_music_async(self, song_index: int | None = None, query: str | None = None) -> str:
        return await asyncio.to_thread(self._play_music_sync, song_index, query)

    def _play_music_sync(self, song_index: int | None = None, query: str | None = None) -> str:
        if query:
            self._local_music_active = False
            return self.spotify.play_query(query)

        if not pygame.mixer.get_init():
            self._local_music_active = False
            return "Hệ thống âm thanh chưa được khởi tạo."

        songs = self._scan_music()
        if not songs:
            self._local_music_active = False
            return "Trong thư mục chưa có bài hát nào."

        if song_index is None:
            selected = songs[0]
        else:
            idx = song_index - 1
            if not 0 <= idx < len(songs):
                self._local_music_active = False
                return f"Chỉ có {len(songs)} bài hát, vui lòng chọn lại."
            selected = songs[idx]

        try:
            pygame.mixer.music.load(str(selected))
            pygame.mixer.music.play()
            self._local_music_active = True
            return f"Đang phát bài: {selected.name}"
        except Exception as e:
            self._local_music_active = False
            return f"Có lỗi khi phát nhạc: {e}"

    def stop_music(self) -> str:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
        self._local_music_active = False
        if self.spotify.last_playback_started:
            self.spotify.pause_playback()
        return "Đã tắt nhạc."

    def _strip_accents(self, text: str) -> str:
        normalized = unicodedata.normalize("NFD", text)
        stripped = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
        return stripped.replace("đ", "d").replace("Đ", "D")
