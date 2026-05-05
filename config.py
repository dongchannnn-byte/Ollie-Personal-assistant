from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

from core.runtime_tools import ensure_runtime_tools_on_path

ensure_runtime_tools_on_path()
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
DEFAULT_OLLAMA_TIMEOUT = 180
DEFAULT_WHISPER_MODEL = "large-v3-turbo"
DEFAULT_WHISPER_LANGUAGE = "vi"
DEFAULT_WHISPER_COMPUTE_TYPE = "int8"
DEFAULT_WHISPER_DEVICE = "cpu"
DEFAULT_SPOTIFY_REDIRECT_URI = "http://127.0.0.1:8888/callback"
CPU_FRIENDLY_WHISPER_MODEL = "small"


@dataclass(frozen=True)
class Settings:
    weather_api_key: str | None
    model_name: str
    ollama_base_url: str
    ollama_timeout: int
    request_timeout: int
    music_dir: Path
    whisper_model: str
    whisper_language: str
    whisper_compute_type: str
    whisper_device: str
    spotify_client_id: str | None
    spotify_client_secret: str | None
    spotify_redirect_uri: str
    say_voice: str | None = None


def get_settings() -> Settings:
    whisper_device = os.getenv("WHISPER_DEVICE", DEFAULT_WHISPER_DEVICE).strip() or DEFAULT_WHISPER_DEVICE
    return Settings(
        weather_api_key=os.getenv("WEATHER_API_KEY"),
        model_name=_normalize_model_name(os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)),
        ollama_base_url=_normalize_base_url(
            os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        ),
        ollama_timeout=int(os.getenv("OLLAMA_TIMEOUT", str(DEFAULT_OLLAMA_TIMEOUT))),
        request_timeout=int(os.getenv("REQUEST_TIMEOUT", "10")),
        music_dir=BASE_DIR / "assets" / "music",
        whisper_model=_resolve_whisper_model(
            os.getenv("WHISPER_MODEL", DEFAULT_WHISPER_MODEL),
            whisper_device,
        ),
        whisper_language=os.getenv("WHISPER_LANGUAGE", DEFAULT_WHISPER_LANGUAGE).strip()
        or DEFAULT_WHISPER_LANGUAGE,
        whisper_compute_type=os.getenv(
            "WHISPER_COMPUTE_TYPE",
            DEFAULT_WHISPER_COMPUTE_TYPE,
        ).strip()
        or DEFAULT_WHISPER_COMPUTE_TYPE,
        whisper_device=whisper_device,
        spotify_client_id=os.getenv("SPOTIFY_CLIENT_ID"),
        spotify_client_secret=os.getenv("SPOTIFY_CLIENT_SECRET"),
        spotify_redirect_uri=os.getenv(
            "SPOTIFY_REDIRECT_URI",
            DEFAULT_SPOTIFY_REDIRECT_URI,
        ).strip()
        or DEFAULT_SPOTIFY_REDIRECT_URI,
        say_voice=(os.getenv("OLLIE_SAY_VOICE") or "").strip() or None,
    )


def _normalize_base_url(value: str) -> str:
    return value.strip().rstrip("/") or DEFAULT_OLLAMA_BASE_URL


def _normalize_model_name(model_name: str) -> str:
    normalized = model_name.strip()
    return normalized or DEFAULT_OLLAMA_MODEL


def _resolve_whisper_model(model_name: str, device: str) -> str:
    normalized_model = model_name.strip() or DEFAULT_WHISPER_MODEL
    normalized_device = device.strip().lower() or DEFAULT_WHISPER_DEVICE

    if normalized_device == "cpu" and normalized_model in {
        "large",
        "large-v3",
        "large-v3-turbo",
        "medium",
    }:
        return CPU_FRIENDLY_WHISPER_MODEL

    return normalized_model
