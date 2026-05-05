import shutil
import subprocess

try:
    import pyttsx3
except ImportError:  # pragma: no cover - optional dependency at runtime
    pyttsx3 = None


class Mouth:
    def __init__(self, preferred_voice: str | None = None):
        self.say_path = shutil.which("say")
        self.say_voice = self._resolve_say_voice(preferred_voice) if self.say_path else None
        self.engine = None

        if not self.say_path and pyttsx3 is not None:
            try:
                self.engine = pyttsx3.init()
            except Exception:
                self.engine = None

    def speak(self, text: str) -> None:
        if not text:
            return

        print(text)

        try:
            if self.say_path:
                command = [self.say_path]
                if self.say_voice:
                    command.extend(["-v", self.say_voice])
                command.append(text)
                subprocess.run(command, check=True)
                return

            if self.engine is not None:
                self.engine.say(text)
                self.engine.runAndWait()
                return

            print("Lỗi module nói: không tìm thấy backend TTS phù hợp trên hệ thống.")
        except Exception as e:
            print(f"Lỗi module nói: {e}")

    def _detect_vietnamese_voice(self) -> str | None:
        try:
            result = subprocess.run(
                [self.say_path, "-v", "?"],
                check=True,
                capture_output=True,
                text=True,
            )
        except Exception:
            return None

        for line in result.stdout.splitlines():
            if line.startswith("Linh"):
                return "Linh"
        return None

    def _resolve_say_voice(self, preferred_voice: str | None) -> str | None:
        if not self.say_path:
            return None

        available = self._list_available_voices()
        if preferred_voice:
            normalized = preferred_voice.strip()
            if normalized and normalized in available:
                return normalized

        # fallback to Vietnamese voice when available
        if "Linh" in available:
            return "Linh"

        return available[0] if available else None

    def _list_available_voices(self) -> list[str]:
        if not self.say_path:
            return []

        try:
            result = subprocess.run(
                [self.say_path, "-v", "?"],
                check=True,
                capture_output=True,
                text=True,
            )
        except Exception:
            return []

        voices: list[str] = []
        for line in result.stdout.splitlines():
            name = line.split(maxsplit=1)[0].strip()
            if name:
                voices.append(name)
        return voices


def list_say_voices() -> list[str]:
    say_path = shutil.which("say")
    if not say_path:
        return []

    try:
        result = subprocess.run(
            [say_path, "-v", "?"],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        return []

    voices: list[str] = []
    for line in result.stdout.splitlines():
        name = line.split(maxsplit=1)[0].strip()
        if name and name not in voices:
            voices.append(name)
    return voices
