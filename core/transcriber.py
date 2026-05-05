from __future__ import annotations

import os
import tempfile
import threading
import wave
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError

from config import Settings, get_settings


class SpeechTranscriber:
    _cache: dict[tuple[str, str, str], object] = {}
    _lock = threading.Lock()
    _executor = ThreadPoolExecutor(max_workers=1)  # Single worker để tránh race condition
    _whisper_model_class: object | None = None  # Lazy-loaded class

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    @property
    def is_available(self) -> bool:
        try:
            self._ensure_whisper_loaded()
            return True
        except (ImportError, RuntimeError):
            return False

    def _ensure_whisper_loaded(self) -> None:
        """Lazy-load WhisperModel on first use."""
        global SpeechTranscriber
        if SpeechTranscriber._whisper_model_class is not None:
            return
        
        try:
            from faster_whisper import WhisperModel
            SpeechTranscriber._whisper_model_class = WhisperModel
        except ImportError as e:
            raise RuntimeError(
                "Thiếu faster-whisper nên không thể nhận dạng giọng nói local. "
                "Cài đặt: pip install faster-whisper"
            ) from e

    def transcribe_wav_bytes(self, wav_data: bytes) -> str | None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
            temp_path = Path(temp_file.name)
            temp_file.write(wav_data)

        try:
            return self.transcribe_file(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)

    def transcribe_pcm_bytes(
        self,
        raw_audio: bytes,
        sample_rate: int,
        sample_width: int = 2,
        channels: int = 1,
    ) -> str | None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
            temp_path = Path(temp_file.name)

        try:
            with wave.open(str(temp_path), "wb") as wav_file:
                wav_file.setnchannels(channels)
                wav_file.setsampwidth(sample_width)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(raw_audio)
            return self.transcribe_file(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)

    def transcribe_file(self, audio_path: str | Path) -> str | None:
        try:
            self._ensure_whisper_loaded()
        except RuntimeError as e:
            print(f"❌ {e}")
            return None

        try:
            model = self._get_model()

            future = self._executor.submit(
                self._do_transcribe,
                model,
                audio_path
            )
            
            try:
                text = future.result(timeout=20)
                return text
            except TimeoutError:
                future.cancel()
                raise RuntimeError(
                    "Whisper local chạy quá lâu. Hãy đổi Whisper Model sang base hoặc small."
                )
        except Exception as e:
            print(f"❌ Lỗi khi transcribe: {e}")
            return None
    
    def _do_transcribe(self, model, audio_path: str | Path) -> str | None:
        """Hàm con để transcribe audio."""
        try:
            print(f"⏳ Đang xử lý giọng nói bằng {self.settings.whisper_model}...")
            segments, _info = model.transcribe(
                str(audio_path),
                language=self.settings.whisper_language,
                beam_size=1,  # Giảm từ 5 để tăng tốc độ
                best_of=1,    # Giảm từ 5 để tăng tốc độ
                temperature=0.0,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            text = " ".join(segment.text.strip() for segment in segments if segment.text).strip()
            if text:
                print(f"✓ Xong: \"{text}\"")
            else:
                print("⚠ Không tìm thấy nội dung trong giọng nói.")
            return text.lower() if text else None
        except Exception as e:
            print(f"❌ Lỗi trong quá trình transcribe: {e}")
            return None

    def warmup(self) -> None:
        try:
            self._ensure_whisper_loaded()
            self._get_model()
        except (RuntimeError, ImportError):
            pass

    def describe(self) -> str:
        try:
            self._ensure_whisper_loaded()
            return f"faster-whisper ({self.settings.whisper_model})"
        except (RuntimeError, ImportError):
            return "SpeechRecognition cloud fallback"

    def _get_model(self) -> object:
        """Get cached Whisper model or create new one (lazy-loaded)."""
        self._ensure_whisper_loaded()
        WhisperModel = self._whisper_model_class
        
        cache_key = (
            self.settings.whisper_model,
            self.settings.whisper_device,
            self.settings.whisper_compute_type,
        )
        with self._lock:
            if cache_key not in self._cache:
                self._cache[cache_key] = WhisperModel(
                    self.settings.whisper_model,
                    device=self.settings.whisper_device,
                    compute_type=self.settings.whisper_compute_type,
                )
            return self._cache[cache_key]


_shared_transcriber: SpeechTranscriber | None = None


def get_transcriber(settings: Settings | None = None) -> SpeechTranscriber:
    global _shared_transcriber
    if _shared_transcriber is None:
        _shared_transcriber = SpeechTranscriber(settings)
    return _shared_transcriber


def transcribe_wav_bytes(wav_data: bytes, settings: Settings | None = None) -> str | None:
    return get_transcriber(settings).transcribe_wav_bytes(wav_data)


def transcribe_pcm_bytes(
    raw_audio: bytes,
    sample_rate: int,
    sample_width: int = 2,
    channels: int = 1,
    settings: Settings | None = None,
) -> str | None:
    return get_transcriber(settings).transcribe_pcm_bytes(
        raw_audio,
        sample_rate=sample_rate,
        sample_width=sample_width,
        channels=channels,
    )
