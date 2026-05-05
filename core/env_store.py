from pathlib import Path

from dotenv import dotenv_values

from config import (
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_SPOTIFY_REDIRECT_URI,
    DEFAULT_WHISPER_COMPUTE_TYPE,
    DEFAULT_WHISPER_DEVICE,
    DEFAULT_WHISPER_LANGUAGE,
    DEFAULT_WHISPER_MODEL,
    _normalize_base_url,
    _normalize_model_name,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT_DIR / ".env"
KNOWN_ENV_KEYS = (
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
    "OLLAMA_TIMEOUT",
    "WEATHER_API_KEY",
    "REQUEST_TIMEOUT",
    "WHISPER_MODEL",
    "WHISPER_LANGUAGE",
    "WHISPER_COMPUTE_TYPE",
    "WHISPER_DEVICE",
    "SPOTIFY_CLIENT_ID",
    "SPOTIFY_CLIENT_SECRET",
    "SPOTIFY_REDIRECT_URI",
    "OLLIE_SAY_VOICE",
)
LEGACY_ENV_KEYS = (
    "MIC_DEVICE_INDEX",
    "XAI_API_KEY",
    "XAI_MODEL",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
)


def load_env_settings(env_path: Path | None = None) -> dict[str, str]:
    path = env_path or ENV_FILE
    values = dotenv_values(path)
    return {
        "OLLAMA_BASE_URL": _normalize_base_url(
            str(values.get("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_BASE_URL)
        ),
        "OLLAMA_MODEL": _normalize_model_name(
            str(values.get("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL)
        ),
        "OLLAMA_TIMEOUT": str(values.get("OLLAMA_TIMEOUT") or DEFAULT_OLLAMA_TIMEOUT),
        "WEATHER_API_KEY": "" if values.get("WEATHER_API_KEY") is None else str(values.get("WEATHER_API_KEY")),
        "REQUEST_TIMEOUT": str(values.get("REQUEST_TIMEOUT") or "10"),
        "WHISPER_MODEL": str(values.get("WHISPER_MODEL") or DEFAULT_WHISPER_MODEL),
        "WHISPER_LANGUAGE": str(values.get("WHISPER_LANGUAGE") or DEFAULT_WHISPER_LANGUAGE),
        "WHISPER_COMPUTE_TYPE": str(
            values.get("WHISPER_COMPUTE_TYPE") or DEFAULT_WHISPER_COMPUTE_TYPE
        ),
        "WHISPER_DEVICE": str(values.get("WHISPER_DEVICE") or DEFAULT_WHISPER_DEVICE),
        "SPOTIFY_CLIENT_ID": "" if values.get("SPOTIFY_CLIENT_ID") is None else str(values.get("SPOTIFY_CLIENT_ID")),
        "SPOTIFY_CLIENT_SECRET": "" if values.get("SPOTIFY_CLIENT_SECRET") is None else str(values.get("SPOTIFY_CLIENT_SECRET")),
        "SPOTIFY_REDIRECT_URI": str(
            values.get("SPOTIFY_REDIRECT_URI") or DEFAULT_SPOTIFY_REDIRECT_URI
        ),
        "OLLIE_SAY_VOICE": "" if values.get("OLLIE_SAY_VOICE") is None else str(values.get("OLLIE_SAY_VOICE")),
    }


def save_env_settings(updates: dict[str, str], env_path: Path | None = None) -> Path:
    path = env_path or ENV_FILE
    current = {
        str(key): "" if value is None else str(value)
        for key, value in dotenv_values(path).items()
    }

    for legacy_key in LEGACY_ENV_KEYS:
        current.pop(legacy_key, None)

    for key, value in updates.items():
        current[key] = value.strip()

    current["OLLAMA_BASE_URL"] = _normalize_base_url(
        current.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
    )
    current["OLLAMA_MODEL"] = _normalize_model_name(
        current.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    )
    current["OLLAMA_TIMEOUT"] = current.get("OLLAMA_TIMEOUT") or str(DEFAULT_OLLAMA_TIMEOUT)
    current["REQUEST_TIMEOUT"] = current.get("REQUEST_TIMEOUT") or "10"
    current["WHISPER_MODEL"] = current.get("WHISPER_MODEL") or DEFAULT_WHISPER_MODEL
    current["WHISPER_LANGUAGE"] = current.get("WHISPER_LANGUAGE") or DEFAULT_WHISPER_LANGUAGE
    current["WHISPER_COMPUTE_TYPE"] = (
        current.get("WHISPER_COMPUTE_TYPE") or DEFAULT_WHISPER_COMPUTE_TYPE
    )
    current["WHISPER_DEVICE"] = current.get("WHISPER_DEVICE") or DEFAULT_WHISPER_DEVICE
    current["SPOTIFY_REDIRECT_URI"] = (
        current.get("SPOTIFY_REDIRECT_URI") or DEFAULT_SPOTIFY_REDIRECT_URI
    )
    current["OLLIE_SAY_VOICE"] = current.get("OLLIE_SAY_VOICE", "")

    ordered_keys = list(KNOWN_ENV_KEYS) + sorted(key for key in current if key not in KNOWN_ENV_KEYS)
    lines = [f"{key}={_format_env_value(current.get(key, ''))}" for key in ordered_keys]
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path


def _format_env_value(value: str) -> str:
    if not value:
        return ""

    if any(char.isspace() for char in value) or "#" in value:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'

    return value
