import re
import unicodedata

PLAY_MARKERS = (
    "phát nhạc",
    "mở nhạc",
    "bật nhạc",
    "phát bài hát",
    "mở bài hát",
    "bật bài hát",
    "phát bài",
    "mở bài",
    "bật bài",
)

STOP_MARKERS = ("dừng nhạc", "tắt nhạc", "ngừng nhạc")
EXIT_MARKERS = ("tạm biệt", "tắt máy", "thoát")
HELP_MARKERS = (
    "bạn làm được gì",
    "bạn có thể làm gì",
    "làm được gì",
    "trợ giúp",
    "hướng dẫn",
    "help",
)
MIC_TEST_MARKERS = (
    "test mic",
    "kiểm tra mic",
    "thử mic",
    "test microphone",
    "kiểm tra microphone",
)
SPEAKER_TEST_MARKERS = (
    "test loa",
    "kiểm tra loa",
    "thử loa",
    "test speaker",
    "kiểm tra speaker",
)
OLLAMA_TEST_MARKERS = (
    "test ollama",
    "kiểm tra ollama",
    "thử ollama",
    "test model",
    "kiểm tra model",
)
STATUS_MARKERS = (
    "trạng thái",
    "tình trạng",
    "kiểm tra hệ thống",
    "kiểm tra trạng thái",
    "báo cáo hệ thống",
)
WEATHER_MARKERS = (
    "thời tiết ở ",
    "thời tiết tại ",
    "dự báo thời tiết ở ",
    "dự báo thời tiết tại ",
    "thời tiết ",
    "dự báo thời tiết ",
)
WEATHER_SUFFIXES = (
    "thế nào",
    "ra sao",
    "hôm nay",
    "bây giờ",
    "hiện tại",
    "như nào",
    "sao rồi",
    "được không",
    "không",
    "như thế nào",
)

# City name mapping - Vietnamese names/nicknames to Vietnamese display names
CITY_MAPPING = {
    "sài gòn": "Hồ Chí Minh",
    "sgn": "Hồ Chí Minh",
    "tp hcm": "Hồ Chí Minh",
    "hcm": "Hồ Chí Minh",
    "tp ho chi minh": "Hồ Chí Minh",
    "hà nội": "Hà Nội",
    "ha noi": "Hà Nội",
    "hà nôi": "Hà Nội",
    "da nang": "Đà Nẵng",
    "đà nẵng": "Đà Nẵng",
    "da nang city": "Đà Nẵng",
    "đồng nai": "Đồng Nai",
    "dong nai": "Đồng Nai",
    "hai phong": "Hải Phòng",
    "hải phòng": "Hải Phòng",
    "can tho": "Cần Thơ",
    "cần thơ": "Cần Thơ",
    "nha trang": "Nha Trang",
    "huế": "Huế",
    "hue": "Huế",
}


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    without_marks = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return without_marks.replace("đ", "d").replace("Đ", "D")


def _canonical(text: str) -> str:
    return _strip_accents(text).lower().strip()


def _extract_after_marker(text: str, marker_groups: tuple[str, ...]) -> str | None:
    lowered = text.lower().strip()
    canonical = _canonical(lowered)

    for marker in marker_groups:
        marker_canonical = _canonical(marker)
        index = canonical.find(marker_canonical)
        if index < 0:
            continue

        remainder = lowered[index + len(marker_canonical) :].strip(" ?!.,")
        return remainder or None

    return None


def extract_song_index(text: str) -> int | None:
    match = re.search(r"\b(\d+)\b", text)
    return int(match.group(1)) if match else None


def extract_music_query(text: str) -> str | None:
    remainder = _extract_after_marker(text, PLAY_MARKERS)
    if not remainder:
        return None

    for prefix in (
        "của ",
        "giúp mình ",
        "giúp tôi ",
        "cho mình ",
        "cho tôi ",
        "bài hát ",
        "bài ",
        "nhạc ",
        "hát ",
        "ca khúc ",
        "ca sĩ ",
        "nghệ sĩ ",
    ):
        prefix_canonical = _canonical(prefix)
        while _canonical(remainder).startswith(prefix_canonical):
            remainder = remainder[len(prefix) :].strip(" ?!.,")

    for suffix in (" nhé", " nha", " đi", " cho mình", " cho tôi", " giúp mình", " giúp tôi"):
        suffix_canonical = _canonical(suffix)
        if _canonical(remainder).endswith(suffix_canonical):
            remainder = remainder[: -len(suffix)].strip(" ?!.,")

    return remainder or None


def _normalize_city_name(city: str) -> str:
    """Normalize Vietnamese city names to official names for weather API."""
    city_lower = _canonical(city)
    # Check against mapping
    for key, value in CITY_MAPPING.items():
        if _canonical(key) == city_lower:
            return value
    return city.title()


def extract_city(text: str) -> str:
    city = _extract_after_marker(text, WEATHER_MARKERS)
    if city:
        # Remove common Vietnamese city prefixes
        city_prefixes = ("thành phố ", "tỉnh ", "thành phố")
        for prefix in city_prefixes:
            prefix_canonical = _canonical(prefix)
            if _canonical(city).startswith(prefix_canonical):
                city = city[len(prefix):].strip(" ?!.,")
                break
        
        # Remove suffixes
        for suffix in WEATHER_SUFFIXES:
            suffix_canonical = _canonical(suffix)
            if _canonical(city).endswith(suffix_canonical):
                city = city[: -len(suffix)].strip(" ?!.,")
                break  # Only remove first matching suffix
        
        # Normalize city name
        return _normalize_city_name(city) if city else "Hanoi"

    return "Hanoi"


def parse_rule_command(text: str) -> dict[str, object] | None:
    lowered = text.lower().strip()
    canonical = _canonical(text)

    if any(_canonical(phrase) in canonical for phrase in EXIT_MARKERS):
        return {"intent": "exit"}

    if any(_canonical(phrase) in canonical for phrase in HELP_MARKERS):
        return {"intent": "help"}

    if any(_canonical(phrase) in canonical for phrase in MIC_TEST_MARKERS):
        return {"intent": "test_mic"}

    if any(_canonical(phrase) in canonical for phrase in SPEAKER_TEST_MARKERS):
        return {"intent": "test_speaker"}

    if any(_canonical(phrase) in canonical for phrase in OLLAMA_TEST_MARKERS):
        return {"intent": "test_ollama"}

    if any(_canonical(phrase) in canonical for phrase in STOP_MARKERS):
        return {"intent": "stop_music"}

    if any(_canonical(phrase) in canonical for phrase in STATUS_MARKERS):
        return {"intent": "status"}

    if any(_canonical(phrase) in canonical for phrase in PLAY_MARKERS):
        song_index = extract_song_index(lowered)
        query = None if song_index is not None else extract_music_query(lowered)
        return {
            "intent": "play_music",
            "song_index": song_index,
            "query": query,
        }

    if "thoi tiet" in canonical or "du bao thoi tiet" in canonical:
        return {
            "intent": "weather",
            "city": extract_city(lowered),
        }

    return None
