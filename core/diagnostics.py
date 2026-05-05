import platform
import shutil
from pathlib import Path

import pygame
import requests

try:
    import pyaudio
except ImportError:  # pragma: no cover - optional dependency at runtime
    pyaudio = None

from config import Settings, get_settings
from core.hearing import Ear
from core.spotify_service import SpotifyService
from core.transcriber import get_transcriber


def collect_runtime_diagnostics(settings: Settings | None = None) -> dict[str, object]:
    active_settings = settings or get_settings()
    ear = Ear()
    music_ready, music_message = _check_music_output()
    ollama_ready, ollama_message, ollama_models = _check_ollama(active_settings)
    transcriber = get_transcriber(active_settings)
    spotify_status = SpotifyService(active_settings).get_runtime_status()

    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "ollama_base_url": active_settings.ollama_base_url,
        "weather_key": bool(active_settings.weather_api_key),
        "model_name": active_settings.model_name,
        "ollama_timeout": active_settings.ollama_timeout,
        "timeout": active_settings.request_timeout,
        "music_dir": active_settings.music_dir,
        "music_files": len(list(Path(active_settings.music_dir).glob("*.mp3"))),
        "flac_path": shutil.which("flac"),
        "say_path": shutil.which("say"),
        "pyaudio_available": pyaudio is not None,
        "whisper_backend": transcriber.describe(),
        "whisper_available": transcriber.is_available,
        "spotify_configured": bool(
            active_settings.spotify_client_id and active_settings.spotify_client_secret
        ),
        "spotify_search_ready": spotify_status["search_ready"],
        "spotify_playback_ready": spotify_status["playback_ready"],
        "spotify_public_api_ready": spotify_status["public_api_ready"],
        "spotify_private_api_ready": spotify_status["private_api_ready"],
        "spotify_device_count": spotify_status["device_count"],
        "spotify_device_names": spotify_status["device_names"],
        "spotify_note": spotify_status["note"],
        "audio_mode": "Default laptop microphone and speakers",
        "ear_available": ear.is_available,
        "ear_startup_message": ear.startup_message,
        "ear_error": ear.error_message,
        "music_output_ready": music_ready,
        "music_output_message": music_message,
        "ollama_ready": ollama_ready,
        "ollama_message": ollama_message,
        "ollama_models": ollama_models,
    }


def format_runtime_diagnostics(diagnostics: dict[str, object]) -> str:
    lines = [
        "=== System ===",
        f"Platform: {diagnostics['platform']}",
        f"Python: {diagnostics['python']}",
        "",
        "=== Config ===",
        f"OLLAMA_BASE_URL: {diagnostics['ollama_base_url']}",
        f"OLLAMA_TIMEOUT: {diagnostics['ollama_timeout']}",
        f"WEATHER_API_KEY: {_format_bool(diagnostics['weather_key'])}",
        f"OLLAMA_MODEL: {diagnostics['model_name']}",
        f"REQUEST_TIMEOUT: {diagnostics['timeout']}",
        f"MUSIC_DIR: {diagnostics['music_dir']}",
        f"Music files: {diagnostics['music_files']}",
        f"Audio mode: {diagnostics['audio_mode']}",
        "",
        "=== Tools ===",
        f"flac: {diagnostics['flac_path'] or 'missing'}",
        f"say: {diagnostics['say_path'] or 'missing'}",
        f"pyaudio: {_format_bool(diagnostics['pyaudio_available'])}",
        f"whisper: {_format_bool(diagnostics['whisper_available'])}",
        f"whisper backend: {diagnostics['whisper_backend']}",
        f"spotify config: {_format_bool(diagnostics['spotify_configured'])}",
        f"spotify search api: {_format_bool(diagnostics['spotify_search_ready'])}",
        f"spotify playback auth: {_format_bool(diagnostics['spotify_private_api_ready'])}",
        f"spotify devices: {diagnostics['spotify_device_names']}",
        f"spotify note: {diagnostics['spotify_note']}",
        "",
        "=== Ollama ===",
        f"Service ready: {diagnostics['ollama_ready']}",
        f"Service message: {diagnostics['ollama_message']}",
        f"Installed models: {diagnostics['ollama_models']}",
        "",
        "=== Microphone ===",
        f"Default microphone ready: {diagnostics['ear_available']}",
        f"Startup message: {diagnostics['ear_startup_message']}",
        f"Error: {diagnostics['ear_error']}",
        "",
        "=== Speakers ===",
        f"Music output ready: {diagnostics['music_output_ready']}",
        f"Music output message: {diagnostics['music_output_message']}",
    ]
    return "\n".join(lines)


def _check_music_output() -> tuple[bool, str]:
    if pyaudio is None:
        return False, "PyAudio chưa được cài đặt."

    if not _has_default_output_device():
        return False, "Khong tim thay loa mac dinh cua laptop."

    try:
        pygame.mixer.init()
        return True, "Khoi tao pygame.mixer thanh cong voi loa mac dinh."
    except pygame.error as e:
        return False, f"Khoi tao pygame.mixer that bai: {e}"
    finally:
        if pygame.mixer.get_init():
            pygame.mixer.quit()


def _has_default_output_device() -> bool:
    if pyaudio is None:
        return False

    audio = pyaudio.PyAudio()
    try:
        audio.get_default_output_device_info()
        return True
    except OSError:
        return False
    finally:
        audio.terminate()


def _format_bool(value: object) -> str:
    return "set" if value else "missing"


def _check_ollama(settings: Settings) -> tuple[bool, str, str]:
    try:
        response = requests.get(
            f"{settings.ollama_base_url}/api/tags",
            timeout=min(settings.request_timeout, 10),
        )
        response.raise_for_status()
        models = response.json().get("models", [])
        model_names = ", ".join(model.get("name", "") for model in models[:5]) or "none"
        if any(model.get("name") == settings.model_name for model in models):
            return True, "Ollama đang sẵn sàng.", model_names
        return False, f"Chưa pull model {settings.model_name}.", model_names
    except requests.RequestException as e:
        return False, f"Không kết nối được Ollama: {e}", "unavailable"
