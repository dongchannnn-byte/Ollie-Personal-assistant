# OLLIE Personal Assistant

Voice-first desktop assistant with local STT (faster-whisper), LLM via Ollama, and optional Spotify playback.

## Features
- Voice interaction with wake word and continuous conversation mode
- Text input fallback
- Weather lookup via OpenWeatherMap
- Local music playback and Spotify search/playback

## Requirements
- Python 3.11+ (tested with 3.12)
- macOS or Linux recommended for audio tooling
- Optional: Ollama running locally or on LAN

## Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Environment
Create a `.env` file in the project root:
```
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
OLLAMA_TIMEOUT=180
WEATHER_API_KEY=your_openweathermap_key
REQUEST_TIMEOUT=10
WHISPER_MODEL=large-v3-turbo
WHISPER_LANGUAGE=vi
WHISPER_COMPUTE_TYPE=int8
WHISPER_DEVICE=cpu
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
OLLIE_SAY_VOICE=
```

## Run
Desktop UI:
```bash
.venv/bin/python main.py
```

CLI mode:
```bash
.venv/bin/python main.py --cli
```

## Tests
```bash
.venv/bin/python -m pytest tests -q
```

## Notes
- Wake word and speech matching are handled in `ui/desktop_app.py`.
- Weather data is fetched from OpenWeatherMap.
- If voice dependencies are missing, the app falls back to text input.
