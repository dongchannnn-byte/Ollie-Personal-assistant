from __future__ import annotations

import math
import os
import queue
import struct
import threading
import time
import unicodedata
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import pyaudio
except ImportError:  # pragma: no cover - optional dependency at runtime
    pyaudio = None

try:
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency at runtime
    sr = None

from config import get_settings
from core.assistant_service import AssistantReply, OllieAssistant
from core.chat_store import ChatStore
from core.env_store import load_env_settings, save_env_settings
from core.hearing import Ear
from core.runtime_tools import ensure_runtime_tools_on_path
from core.speaking import list_say_voices
from core.transcriber import get_transcriber, transcribe_pcm_bytes

ensure_runtime_tools_on_path()

COLORS = {
    "bg": "#020812",
    "bg_alt": "#071421",
    "panel": "#081522",
    "panel_alt": "#0d1d2c",
    "border": "#17354e",
    "accent": "#1486bf",
    "accent_hover": "#1ea0dc",
    "accent_soft": "#54d8ff",
    "text": "#ffffff",
    "text_muted": "#9bb4cf",
    "text_soft": "#7fa1bf",
    "warning_bg": "#57341d",
    "warning_border": "#ffb866",
    "error_bg": "#5b1f2c",
    "error_border": "#ff6a89",
    "listening_bg": "#0c4967",
    "listening_border": "#54d8ff",
    "processing_bg": "#20355f",
    "processing_border": "#7fb0ff",
}

FONTS = {
    "title": ("Avenir Next", 34, "bold"),
    "subtitle": ("Avenir Next", 15),
    "status": ("Avenir Next", 12, "bold"),
    "hint": ("Avenir Next", 18, "bold"),
    "body": ("Avenir Next", 14),
    "body_small": ("Avenir Next", 12),
    "role": ("Avenir Next", 10, "bold"),
    "button": ("Avenir Next", 12, "bold"),
}

MAX_VOICE_CAPTURE_SECONDS = 15
VOICE_ACTIVITY_THRESHOLD = 0.08
VOICE_SILENCE_THRESHOLD = 0.025
VOICE_END_SILENCE_SECONDS = 1.2
VOICE_START_TIMEOUT_SECONDS = 3.5
WAKE_WORD_DEFAULT = "ô li ơi"
WAKE_WORD_COOLDOWN_SECONDS = 6.0
WAKE_WORD_LISTEN_TIMEOUT_SECONDS = 3.0
FOLLOW_UP_DELAY_MS = 400
STOP_LISTEN_PHRASES = {
    "dung nghe",
    "tam dung",
    "ngung nghe",
    "tat nghe",
    "stop listening",
    "tam biet",
}


def _voice_stack_available() -> bool:
    return pyaudio is not None and sr is not None


def _compute_level(frame: bytes) -> float:
    if not frame:
        return 0.0

    total = 0
    count = 0
    for (sample,) in struct.iter_unpack("<h", frame):
        total += sample * sample
        count += 1

    if count == 0:
        return 0.0

    rms = math.sqrt(total / count)
    return min(1.0, rms / 5000.0)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


def _within_one_edit(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False

    # Simple edit-distance check with early exit (<= 1)
    i = 0
    j = 0
    edits = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue

        edits += 1
        if edits > 1:
            return False

        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1

    if i < len(a) or j < len(b):
        edits += 1

    return edits <= 1


def _contains_wake_word(text: str, wake_word: str) -> bool:
    cleaned = _strip_accents(text).lower()
    token = _strip_accents(wake_word).lower()
    if token in cleaned:
        return True

    text_tokens = [t for t in cleaned.split() if t]
    wake_tokens = [t for t in token.split() if t]
    if not text_tokens or not wake_tokens:
        return False

    window = len(wake_tokens)
    threshold = 0.7
    best_ratio = 0.0

    for idx in range(0, max(1, len(text_tokens) - window + 1)):
        chunk = text_tokens[idx:idx + window]
        if len(chunk) != window:
            continue

        matches = 0
        for w, c in zip(wake_tokens, chunk):
            if _within_one_edit(w, c):
                matches += 1

        ratio = matches / len(wake_tokens)
        if ratio > best_ratio:
            best_ratio = ratio
        if ratio >= threshold:
            return True

    return best_ratio >= threshold


def _should_stop_conversation(text: str) -> bool:
    cleaned = _strip_accents(text).lower()
    return any(phrase in cleaned for phrase in STOP_LISTEN_PHRASES)


class AssistantWorker(threading.Thread):
    def __init__(
        self,
        assistant: OllieAssistant,
        text: str,
        speak_response: bool,
        event_queue: queue.Queue[tuple[str, object]],
    ):
        super().__init__(daemon=True)
        self.assistant = assistant
        self.text = text
        self.speak_response = speak_response
        self.event_queue = event_queue

    def run(self) -> None:
        try:
            reply = self.assistant.process_text(self.text, speak_response=self.speak_response)
            self.event_queue.put(("assistant_reply", reply))
        except Exception as e:
            self.event_queue.put(("assistant_error", str(e)))


class VoiceCaptureWorker(threading.Thread):
    def __init__(self, event_queue: queue.Queue[tuple[str, object]]):
        super().__init__(daemon=True)
        self.event_queue = event_queue
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        if not _voice_stack_available():
            self.event_queue.put(
                ("voice_failed", "Chế độ giọng nói chưa sẵn sàng. Hãy cài SpeechRecognition và PyAudio.")
            )
            return

        ear = Ear()
        if not ear.is_available:
            self.event_queue.put(
                ("voice_failed", ear.error_message or "Không tìm thấy microphone mặc định.")
            )
            return

        if ear.startup_message:
            self.event_queue.put(("voice_info", ear.startup_message))

        audio = pyaudio.PyAudio()
        stream = None
        sample_rate = 16000
        frames_per_buffer = 1024
        frames: list[bytes] = []
        max_frames = max(1, int((sample_rate * MAX_VOICE_CAPTURE_SECONDS) / frames_per_buffer))
        silence_stop_frames = max(1, int((sample_rate * VOICE_END_SILENCE_SECONDS) / frames_per_buffer))
        speech_timeout_frames = max(1, int((sample_rate * VOICE_START_TIMEOUT_SECONDS) / frames_per_buffer))
        speech_started = False
        quiet_frames = 0

        try:
            try:
                device_info = audio.get_default_input_device_info()
                sample_rate = int(device_info.get("defaultSampleRate", 16000))
                max_frames = max(1, int((sample_rate * MAX_VOICE_CAPTURE_SECONDS) / frames_per_buffer))
                silence_stop_frames = max(
                    1,
                    int((sample_rate * VOICE_END_SILENCE_SECONDS) / frames_per_buffer),
                )
                speech_timeout_frames = max(
                    1,
                    int((sample_rate * VOICE_START_TIMEOUT_SECONDS) / frames_per_buffer),
                )
            except OSError:
                sample_rate = 16000
            stream = audio.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=sample_rate,
                input=True,
                frames_per_buffer=frames_per_buffer,
            )

            while not self._stop_event.is_set():
                frame = stream.read(frames_per_buffer, exception_on_overflow=False)
                frames.append(frame)
                level = _compute_level(frame)
                self.event_queue.put(("voice_level", level))

                if level >= VOICE_ACTIVITY_THRESHOLD:
                    speech_started = True
                    quiet_frames = 0
                elif speech_started and level <= VOICE_SILENCE_THRESHOLD:
                    quiet_frames += 1
                else:
                    quiet_frames = 0

                if speech_started and quiet_frames >= silence_stop_frames:
                    self._stop_event.set()
                    break

                if not speech_started and len(frames) >= speech_timeout_frames:
                    self._stop_event.set()
                    break

                if len(frames) >= max_frames:
                    self._stop_event.set()
        except Exception as e:
            self.event_queue.put(("voice_failed", f"Không thể ghi âm từ microphone: {e}"))
            return
        finally:
            self.event_queue.put(("voice_level", 0.0))
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            audio.terminate()

        raw_audio = b"".join(frames)
        if not raw_audio or not speech_started:
            self.event_queue.put(("voice_failed", "Chưa ghi nhận được âm thanh nào."))
            return

        try:
            transcriber = get_transcriber(get_settings())
            if transcriber.is_available:
                text = transcribe_pcm_bytes(
                    raw_audio,
                    sample_rate=sample_rate,
                    sample_width=2,
                    channels=1,
                )
            else:
                recognizer = sr.Recognizer()
                audio_data = sr.AudioData(raw_audio, sample_rate, 2)
                text = recognizer.recognize_google(audio_data, language="vi-VN")
        except OSError as e:
            self.event_queue.put(
                ("voice_failed", f"Thiếu công cụ hệ thống để xử lý âm thanh: {e}")
            )
            return
        except sr.UnknownValueError:
            self.event_queue.put(("voice_failed", "OLLIE không nghe rõ bạn nói gì."))
            return
        except sr.RequestError:
            self.event_queue.put(
                ("voice_failed", "Không thể kết nối dịch vụ nhận dạng giọng nói lúc này.")
            )
            return
        except RuntimeError as e:
            self.event_queue.put(("voice_failed", f"Lỗi Whisper local: {e}"))
            return

        normalized = text.strip().lower()
        if not normalized:
            self.event_queue.put(("voice_failed", "OLLIE chưa nhận được nội dung hợp lệ."))
            return

        self.event_queue.put(("voice_transcript", normalized))


class WakeWordListener(threading.Thread):
    def __init__(self, event_queue: queue.Queue[tuple[str, object]], wake_word: str):
        super().__init__(daemon=True)
        self.event_queue = event_queue
        self.wake_word = wake_word
        self._stop_event = threading.Event()
        self._pause_until = 0.0

    def stop(self) -> None:
        self._stop_event.set()

    def pause(self, seconds: float) -> None:
        self._pause_until = max(self._pause_until, time.monotonic() + seconds)

    def run(self) -> None:
        if sr is None:
            return

        recognizer = sr.Recognizer()
        try:
            microphone = sr.Microphone()
        except Exception:
            return

        with microphone as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.6)

        while not self._stop_event.is_set():
            if time.monotonic() < self._pause_until:
                time.sleep(0.1)
                continue

            try:
                with microphone as source:
                    audio = recognizer.listen(
                        source,
                        timeout=WAKE_WORD_LISTEN_TIMEOUT_SECONDS,
                        phrase_time_limit=WAKE_WORD_LISTEN_TIMEOUT_SECONDS,
                    )

                transcriber = get_transcriber(get_settings())
                if transcriber.is_available:
                    text = transcriber.transcribe_wav_bytes(audio.get_wav_data())
                else:
                    text = recognizer.recognize_google(audio, language="vi-VN")

                if text and _contains_wake_word(text, self.wake_word):
                    self.event_queue.put(("wake_word", text))
                    self.pause(WAKE_WORD_COOLDOWN_SECONDS)
            except sr.WaitTimeoutError:
                continue
            except sr.UnknownValueError:
                continue
            except sr.RequestError:
                continue
            except Exception:
                continue


class RuntimeWarmupWorker(threading.Thread):
    def __init__(self, event_queue: queue.Queue[tuple[str, object]]):
        super().__init__(daemon=True)
        self.event_queue = event_queue

    def run(self) -> None:
        try:
            transcriber = get_transcriber(get_settings())
            if transcriber.is_available:
                transcriber.warmup()
                self.event_queue.put(("runtime_ready", transcriber.describe()))
        except Exception as e:
            self.event_queue.put(("runtime_warning", str(e)))


class SoundVisualizer(tk.Canvas):
    def __init__(self, master: tk.Misc):
        super().__init__(
            master,
            width=560,
            height=96,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
        )
        self._active = False
        self._target_level = 0.0
        self._display_level = 0.0
        self._phase = 0.0
        self.after(30, self._tick)

    def set_active(self, value: bool) -> None:
        self._active = value
        if not value:
            self._target_level = 0.0

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, level))

    def _tick(self) -> None:
        floor = 0.08 if self._active else 0.0
        target = max(self._target_level, floor)
        self._display_level = (self._display_level * 0.72) + (target * 0.28)
        self._target_level *= 0.55
        if not self._active and self._display_level < 0.01:
            self._display_level = 0.0
        self._phase += 0.18
        self._draw()
        self.after(30, self._tick)

    def _draw(self) -> None:
        self.delete("all")
        width = int(self["width"])
        height = int(self["height"])
        margin = 28
        bar_count = 27
        center = (bar_count - 1) / 2.0
        usable_width = max(1, width - (margin * 2))
        spacing = usable_width / max(1, bar_count - 1)
        max_height = height - 16
        center_y = height / 2

        for index in range(bar_count):
            distance = abs(index - center) / center
            envelope = max(0.14, 1.0 - distance**1.6)
            ripple = 0.66 + (0.34 * math.sin(self._phase + (index * 0.42)))
            strength = min(1.0, self._display_level * envelope * ripple * 1.5)
            bar_height = max(10.0, strength * max_height)
            x = margin + (index * spacing)
            y1 = center_y - (bar_height / 2.0)
            y2 = center_y + (bar_height / 2.0)
            color = COLORS["accent_soft"] if strength >= 0.1 else "#17324a"
            if not self._active and strength < 0.1:
                color = "#0d2133"

            self.create_line(
                x,
                y1,
                x,
                y2,
                width=8,
                capstyle=tk.ROUND,
                fill=color,
            )


class MicButton(tk.Canvas):
    def __init__(self, master: tk.Misc, command):
        super().__init__(
            master,
            width=120,
            height=120,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.command = command
        self._listening = False
        self._enabled = True
        self._pulse = 0.0
        self.bind("<Button-1>", self._on_click)
        self.after(32, self._tick)

    def set_listening(self, value: bool) -> None:
        self._listening = value
        self._draw()

    def set_enabled(self, value: bool) -> None:
        self._enabled = value
        self.configure(cursor="hand2" if value else "arrow")
        self._draw()

    def _on_click(self, _event) -> None:
        if self._enabled:
            self.command()

    def _tick(self) -> None:
        if self._listening:
            self._pulse = (self._pulse + 0.05) % 1.0
        elif self._pulse != 0.0:
            self._pulse = 0.0
        self._draw()
        self.after(32, self._tick)

    def _draw(self) -> None:
        self.delete("all")
        size = int(self["width"])
        center = size / 2
        radius = int(size * 0.382)
        scale = radius / 84.0

        if self._listening:
            pulse_radius = radius + 12 + (self._pulse * 8)
            self.create_oval(
                center - pulse_radius,
                center - pulse_radius,
                center + pulse_radius,
                center + pulse_radius,
                outline="#24587a",
                width=2,
            )

        outer_fill = "#071725" if self._enabled else "#08111a"
        inner_fill = "#14314a" if self._listening else "#0e2740"
        border = COLORS["accent_soft"] if self._listening else "#2d85b7"

        self.create_oval(
            center - radius,
            center - radius,
            center + radius,
            center + radius,
            fill=outer_fill,
            outline="",
        )
        inner_r = radius - int(12 * scale)
        self.create_oval(
            center - inner_r,
            center - inner_r,
            center + inner_r,
            center + inner_r,
            fill=inner_fill,
            outline=border,
            width=max(2, int(3 * scale)),
        )

        icon_color = COLORS["text"] if self._enabled else COLORS["text_soft"]
        # draw scaled mic icon
        ox = int(18 * scale)
        oy_top = int(52 * scale)
        oy_bottom = int(4 * scale)
        self.create_oval(
            center - ox,
            center - oy_top,
            center + ox,
            center + oy_bottom,
            outline=icon_color,
            width=max(2, int(6 * scale)),
        )
        arc_w = int(30 * scale)
        self.create_arc(
            center - arc_w,
            center - int(6 * scale),
            center + arc_w,
            center + int(42 * scale),
            start=205,
            extent=130,
            style=tk.ARC,
            outline=icon_color,
            width=max(2, int(6 * scale)),
        )
        self.create_line(center, center + int(8 * scale), center, center + int(42 * scale), fill=icon_color, width=max(2, int(6 * scale)))
        self.create_line(
            center - ox,
            center + int(48 * scale),
            center + ox,
            center + int(48 * scale),
            fill=icon_color,
            width=max(2, int(6 * scale)),
        )


class SettingsDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, on_saved):
        super().__init__(master)
        self.on_saved = on_saved
        self.title("Settings")
        self.configure(bg=COLORS["bg_alt"])
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        values = load_env_settings()

        content = tk.Frame(self, bg=COLORS["bg_alt"], padx=24, pady=22)
        content.pack(fill="both", expand=True)

        self.entries: dict[str, tk.Entry | ttk.Combobox] = {}
        say_voice_options = [""] + list_say_voices()
        fields = (
            ("OLLAMA_BASE_URL", "Ollama Base URL"),
            ("OLLAMA_MODEL", "Ollama Model"),
            ("OLLAMA_TIMEOUT", "Ollama Timeout"),
            ("WEATHER_API_KEY", "Weather API Key"),
            ("REQUEST_TIMEOUT", "Request Timeout"),
            ("WHISPER_MODEL", "Whisper Model"),
            ("WHISPER_LANGUAGE", "Whisper Language"),
            ("WHISPER_COMPUTE_TYPE", "Whisper Compute Type"),
            ("WHISPER_DEVICE", "Whisper Device"),
            ("SPOTIFY_CLIENT_ID", "Spotify Client ID"),
            ("SPOTIFY_CLIENT_SECRET", "Spotify Client Secret"),
            ("SPOTIFY_REDIRECT_URI", "Spotify Redirect URI"),
            ("OLLIE_SAY_VOICE", "macOS Say Voice (optional)"),
        )

        for row, (key, label_text) in enumerate(fields):
            label = tk.Label(
                content,
                text=label_text,
                bg=COLORS["bg_alt"],
                fg=COLORS["text"],
                font=FONTS["body_small"],
                anchor="w",
            )
            label.grid(row=row, column=0, sticky="w", pady=(0, 10))

            if key == "OLLIE_SAY_VOICE":
                combo = ttk.Combobox(
                    content,
                    values=say_voice_options,
                    state="normal",
                    width=38,
                    font=FONTS["body_small"],
                )
                combo.set(values.get(key, ""))
                combo.grid(row=row, column=1, sticky="ew", padx=(18, 0), pady=(0, 10), ipady=4)
                self.entries[key] = combo
            else:
                entry = tk.Entry(
                    content,
                    width=40,
                    bg=COLORS["panel_alt"],
                    fg=COLORS["text"],
                    insertbackground=COLORS["text"],
                    highlightthickness=1,
                    highlightbackground=COLORS["border"],
                    highlightcolor=COLORS["accent"],
                    relief="flat",
                    font=FONTS["body_small"],
                )
                entry.insert(0, values.get(key, ""))
                if key.endswith("API_KEY") or key.endswith("SECRET"):
                    entry.configure(show="*")
                entry.grid(row=row, column=1, sticky="ew", padx=(18, 0), pady=(0, 10), ipady=7)
                self.entries[key] = entry

        content.grid_columnconfigure(1, weight=1)

        helper = tk.Label(
            content,
            text=(
                "Save xong thì đóng và mở lại OLLIE nếu bạn thay đổi Ollama model, "
                "Whisper model, hoặc Spotify credentials."
            ),
            bg=COLORS["bg_alt"],
            fg=COLORS["text_muted"],
            justify="left",
            wraplength=420,
            font=FONTS["body_small"],
        )
        helper.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(4, 18))

        button_row = tk.Frame(content, bg=COLORS["bg_alt"])
        button_row.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e")

        cancel_button = tk.Button(
            button_row,
            text="Cancel",
            command=self.destroy,
            bg="#102131",
            fg=COLORS["text"],
            activebackground="#163249",
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=14,
            pady=8,
            font=FONTS["button"],
        )
        cancel_button.pack(side="left", padx=(0, 10))

        save_button = tk.Button(
            button_row,
            text="Save",
            command=self.save,
            bg=COLORS["accent"],
            fg=COLORS["text"],
            activebackground=COLORS["accent_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=16,
            pady=8,
            font=FONTS["button"],
        )
        save_button.pack(side="left")

        self.bind("<Escape>", lambda _event: self.destroy())
        self.after(20, self._center_on_parent)

    def _center_on_parent(self) -> None:
        parent = self.master
        self.update_idletasks()
        width = max(520, self.winfo_reqwidth())
        height = max(520, self.winfo_reqheight())
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        x = parent_x + max(0, (parent_width - width) // 2)
        y = parent_y + max(0, (parent_height - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def save(self) -> None:
        save_env_settings({key: entry.get() for key, entry in self.entries.items()})
        self.on_saved()
        self.destroy()


class OllieDesktopApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("OLLIE Desktop")
        self.root.geometry("1120x760")
        self.root.minsize(920, 680)
        self.root.configure(bg=COLORS["bg"])
        self.root.option_add("*tearOff", False)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.settings = get_settings()
        self.assistant = OllieAssistant(self.settings)
        self.chat_store = ChatStore()
        self.event_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.assistant_worker: AssistantWorker | None = None
        self.voice_worker: VoiceCaptureWorker | None = None
        self.runtime_warmup_worker: RuntimeWarmupWorker | None = None
        self.wake_listener: WakeWordListener | None = None
        self.wake_word_enabled = tk.BooleanVar(value=True)
        self.conversation_mode = False
        self.history_revealed = False
        self.music_controls_visible = False
        self.toast_after_id: str | None = None
        self.history_filter = "all"

        self._build_menu()
        self._build_ui()
        self.show_manual_input()
        self._load_recent_history()
        self._set_status("Nhấn vào microphone để bắt đầu trò chuyện.", "idle")
        self.root.after(40, self._poll_events)
        self._start_runtime_warmup()
        self._startup_health_check()

        self_test_ms = os.getenv("OLLIE_GUI_SELF_TEST_MS", "").strip()
        if self_test_ms.isdigit():
            self.root.after(int(self_test_ms), self.root.destroy)

        if not _voice_stack_available():
            self.mic_button.set_enabled(False)
            self.voice_hint.configure(text="Voice mode unavailable on this setup")
            self._set_status("Thiếu voice dependency, OLLIE sẽ chạy bằng nhập text.", "warning")
            self.show_manual_input()
            self.wake_word_enabled.set(False)
        else:
            self._set_wake_word_enabled(True)

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self.root, bg=COLORS["panel"], fg=COLORS["text"])

        file_menu = tk.Menu(menu_bar, bg=COLORS["panel"], fg=COLORS["text"])
        file_menu.add_command(label="Exit", command=self.on_close)
        menu_bar.add_cascade(label="File", menu=file_menu)

        settings_menu = tk.Menu(menu_bar, bg=COLORS["panel"], fg=COLORS["text"])
        settings_menu.add_command(label="Open Settings", command=self.open_settings)
        menu_bar.add_cascade(label="Settings", menu=settings_menu)

        history_menu = tk.Menu(menu_bar, bg=COLORS["panel"], fg=COLORS["text"])
        history_menu.add_command(label="Favorite Last Ollie Reply", command=self.favorite_last_reply)
        history_menu.add_command(label="Show Favorites Only", command=self.show_favorites_only)
        history_menu.add_command(label="Show All History", command=self.show_all_history)
        history_menu.add_command(label="Export Conversation", command=self.export_history)
        history_menu.add_command(label="Export Favorites", command=self.export_favorites)
        history_menu.add_command(label="Clear Conversation", command=self.clear_history)
        menu_bar.add_cascade(label="History", menu=history_menu)

        tools_menu = tk.Menu(menu_bar, bg=COLORS["panel"], fg=COLORS["text"])
        tools_menu.add_command(label="Audio Diagnostics", command=self.show_diagnostics)
        tools_menu.add_checkbutton(
            label="Luôn lắng nghe 'Ollie'",
            onvalue=True,
            offvalue=False,
            variable=self.wake_word_enabled,
            command=self._toggle_wake_word,
        )
        menu_bar.add_cascade(label="Tools", menu=tools_menu)

        help_menu = tk.Menu(menu_bar, bg=COLORS["panel"], fg=COLORS["text"])
        help_menu.add_command(label="About OLLIE", command=self.show_about)
        menu_bar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menu_bar)

    def _build_ui(self) -> None:
        self.container = tk.Frame(self.root, bg=COLORS["bg"], padx=40, pady=28)
        self.container.pack(fill="both", expand=True)

        header = tk.Frame(self.container, bg=COLORS["bg"])
        header.pack(fill="x")

        title = tk.Label(
            header,
            text="OLLIE",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONTS["title"],
        )
        title.pack(pady=(0, 6))

        subtitle = tk.Label(
            header,
            text="Voice-first assistant",
            bg=COLORS["bg"],
            fg=COLORS["text_muted"],
            font=FONTS["subtitle"],
        )
        subtitle.pack()

        self.status_label = tk.Label(
            header,
            text="",
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            font=FONTS["status"],
            padx=18,
            pady=10,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.status_label.pack(pady=(16, 0))

        self.toast_label = tk.Label(
            header,
            text="",
            bg=COLORS["warning_bg"],
            fg=COLORS["text"],
            font=FONTS["body_small"],
            padx=12,
            pady=6,
            highlightthickness=1,
            highlightbackground=COLORS["warning_border"],
        )

        self.hero = tk.Frame(self.container, bg=COLORS["bg"])
        self.hero.pack(expand=True)

        self.visualizer = SoundVisualizer(self.hero)
        self.visualizer.pack(pady=(10, 20))

        self.mic_button = MicButton(self.hero, self.toggle_voice_capture)
        self.mic_button.pack()

        self.voice_hint = tk.Label(
            self.hero,
            text="Tap to speak",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONTS["hint"],
        )
        self.voice_hint.pack(pady=(18, 0))

        self.music_controls = tk.Frame(self.hero, bg=COLORS["bg"])
        self.stop_music_button = tk.Button(
            self.music_controls,
            text="Dừng nhạc",
            command=self.request_stop_music,
            bg="#14314a",
            fg=COLORS["text"],
            activebackground="#1a4566",
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=20,
            pady=10,
            font=FONTS["button"],
            cursor="hand2",
        )
        self.stop_music_button.pack()

        self.history_frame = tk.Frame(
            self.container,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=22,
            pady=20,
        )

        history_title = tk.Label(
            self.history_frame,
            text="Conversation",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Avenir Next", 16, "bold"),
            anchor="w",
        )
        history_title.pack(fill="x", pady=(0, 12))

        history_body = tk.Frame(self.history_frame, bg=COLORS["panel"])
        history_body.pack(fill="both", expand=True)

        self.chat_view = tk.Text(
            history_body,
            bg=COLORS["bg_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            relief="flat",
            wrap="word",
            padx=16,
            pady=14,
            font=FONTS["body"],
            height=18,
        )
        self.chat_view.pack(side="left", fill="both", expand=True)
        self.chat_view.configure(state="disabled")

        scrollbar = tk.Scrollbar(history_body, command=self.chat_view.yview)
        scrollbar.pack(side="right", fill="y")
        self.chat_view.configure(yscrollcommand=scrollbar.set)

        self.chat_view.tag_configure("role_user", foreground=COLORS["text_soft"], font=FONTS["role"])
        self.chat_view.tag_configure(
            "role_assistant", foreground=COLORS["text_soft"], font=FONTS["role"]
        )
        self.chat_view.tag_configure(
            "text_user", foreground="#9cdfff", spacing3=10, font=FONTS["body"]
        )
        self.chat_view.tag_configure(
            "text_assistant", foreground=COLORS["text"], spacing3=10, font=FONTS["body"]
        )
        self.chat_view.tag_configure(
            "text_system",
            foreground=COLORS["text_muted"],
            spacing3=10,
            font=("Avenir Next", 13, "italic"),
        )

        # place manual input row in the main container so it's always visible
        self.manual_row = tk.Frame(self.container, bg=COLORS["panel"])

        self.manual_input = tk.Entry(
            self.manual_row,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
            relief="flat",
            font=FONTS["body_small"],
        )
        self.manual_input.pack(side="left", fill="x", expand=True, ipady=10)
        self.manual_input.bind("<Return>", lambda _event: self.submit_manual_text())

        self.manual_send_button = tk.Button(
            self.manual_row,
            text="Send",
            command=self.submit_manual_text,
            bg=COLORS["accent"],
            fg=COLORS["text"],
            activebackground=COLORS["accent_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=16,
            pady=10,
            font=FONTS["button"],
        )
        self.manual_send_button.pack(side="left", padx=(10, 0))

        # add a visible label to clarify the input area
        self.manual_label = tk.Label(
            self.manual_row,
            text="Nhập câu hỏi:",
            bg=COLORS["panel"],
            fg=COLORS["text_soft"],
            font=FONTS["body_small"],
        )
        self.manual_label.pack(side="left", padx=(8, 10))

    def _poll_events(self) -> None:
        while True:
            try:
                event_name, payload = self.event_queue.get_nowait()
            except queue.Empty:
                break
            self._handle_event(event_name, payload)

        self.root.after(40, self._poll_events)

    def _handle_event(self, event_name: str, payload: object) -> None:
        if event_name == "voice_level":
            self.visualizer.set_level(float(payload))
            return

        if event_name == "voice_info":
            self._set_status(str(payload), "listening")
            return

        if event_name == "voice_failed":
            self.on_voice_failed(str(payload))
            return

        if event_name == "voice_transcript":
            self.on_voice_transcript(str(payload))
            return

        if event_name == "wake_word":
            self.on_wake_word(str(payload))
            return

        if event_name == "assistant_reply":
            self.on_assistant_reply(payload)
            return

        if event_name == "assistant_error":
            self.on_assistant_error(str(payload))
            return

        if event_name == "runtime_ready":
            self.on_runtime_ready(str(payload))
            return

        if event_name == "runtime_warning":
            self.on_runtime_warning(str(payload))

    def _set_status(self, text: str, mode: str) -> None:
        palette = {
            "idle": (COLORS["panel_alt"], COLORS["border"]),
            "listening": (COLORS["listening_bg"], COLORS["listening_border"]),
            "processing": (COLORS["processing_bg"], COLORS["processing_border"]),
            "warning": (COLORS["warning_bg"], COLORS["warning_border"]),
            "error": (COLORS["error_bg"], COLORS["error_border"]),
        }
        background, border = palette.get(mode, palette["idle"])
        self.status_label.configure(text=text, bg=background, highlightbackground=border)

    def reveal_history(self) -> None:
        if self.history_revealed:
            return

        self.history_revealed = True
        self.history_frame.pack(fill="both", expand=True, pady=(24, 0))

    def show_manual_input(self) -> None:
        # ensure the history frame is visible so the manual input row can be seen
        if not self.history_revealed:
            self.reveal_history()

        # pack the manual input at the top of the main container (before the hero)
        # so a boxed input remains visible at the top of the app.
        if not self.manual_row.winfo_manager():
            try:
                self.manual_row.pack(fill="x", pady=(12, 12), before=self.hero)
            except Exception:
                # fallback if `before` packing not supported in some Tk versions
                self.manual_row.pack(side="top", fill="x", pady=(12, 12))
        self.manual_input.focus_set()

    def _start_wake_word_listener(self) -> None:
        if not _voice_stack_available() or not self.wake_word_enabled.get():
            return

        if self.wake_listener and self.wake_listener.is_alive():
            return

        self.wake_listener = WakeWordListener(self.event_queue, WAKE_WORD_DEFAULT)
        self.wake_listener.start()

    def _stop_wake_word_listener(self) -> None:
        if self.wake_listener and self.wake_listener.is_alive():
            self.wake_listener.stop()
        self.wake_listener = None

    def _set_wake_word_enabled(self, enabled: bool) -> None:
        self.wake_word_enabled.set(enabled)
        if enabled:
            self._start_wake_word_listener()
            self.show_toast("Đang lắng nghe từ khóa 'Ollie'.", level="info", duration_ms=2200)
        else:
            self._stop_wake_word_listener()
            self.show_toast("Đã tắt lắng nghe từ khóa 'Ollie'.", level="info", duration_ms=2200)

    def _toggle_wake_word(self) -> None:
        self._set_wake_word_enabled(self.wake_word_enabled.get())

    def on_wake_word(self, transcript: str) -> None:
        if self.assistant_worker and self.assistant_worker.is_alive():
            return
        if self.voice_worker and self.voice_worker.is_alive():
            return

        self.append_system_message(f"Nghe được từ khóa: '{transcript}'.")
        self._set_status("Đã nghe 'Ollie' - bắt đầu ghi âm...", "listening")
        self.conversation_mode = True
        self.start_listening()

    def append_message(self, role: str, text: str) -> None:
        self.reveal_history()
        self.chat_store.append(role, text)

        if self.history_filter == "favorites":
            self._render_history_view(favorites_only=True)
            return

        self.chat_view.configure(state="normal")

        if role == "user":
            self.chat_view.insert("end", "YOU\n", ("role_user",))
            self.chat_view.insert("end", f"{text}\n\n", ("text_user",))
        else:
            self.chat_view.insert("end", "OLLIE\n", ("role_assistant",))
            self.chat_view.insert("end", f"{text}\n\n", ("text_assistant",))

        self.chat_view.configure(state="disabled")
        self.chat_view.see("end")
        self.chat_store.append(role, text)

    def append_system_message(self, text: str) -> None:
        self.reveal_history()
        self.chat_store.append("system", text)

        if self.history_filter == "favorites":
            self._render_history_view(favorites_only=True)
            return

        self.chat_view.configure(state="normal")
        self.chat_view.insert("end", f"{text}\n\n", ("text_system",))
        self.chat_view.configure(state="disabled")
        self.chat_view.see("end")
        self.chat_store.append("system", text)

    def show_toast(self, message: str, level: str = "warning", duration_ms: int = 3500) -> None:
        palette = {
            "warning": (COLORS["warning_bg"], COLORS["warning_border"]),
            "error": (COLORS["error_bg"], COLORS["error_border"]),
            "info": (COLORS["processing_bg"], COLORS["processing_border"]),
        }
        background, border = palette.get(level, palette["warning"])
        self.toast_label.configure(
            text=message,
            bg=background,
            highlightbackground=border,
        )
        if not self.toast_label.winfo_ismapped():
            self.toast_label.pack(pady=(10, 0))

        if self.toast_after_id:
            self.root.after_cancel(self.toast_after_id)
        self.toast_after_id = self.root.after(duration_ms, self.hide_toast)

    def hide_toast(self) -> None:
        self.toast_after_id = None
        if self.toast_label.winfo_ismapped():
            self.toast_label.pack_forget()

    def _load_recent_history(self) -> None:
        self._render_history_view(favorites_only=False)

    def _render_history_view(self, *, favorites_only: bool) -> None:
        self.chat_view.configure(state="normal")
        self.chat_view.delete("1.0", "end")

        history = self.chat_store.load_recent(limit=40, favorites_only=favorites_only)
        if not history:
            self.chat_view.configure(state="disabled")
            return

        self.reveal_history()
        for entry in history:
            if entry.role == "user":
                self.chat_view.insert("end", "YOU\n", ("role_user",))
                self.chat_view.insert("end", f"{entry.text}\n\n", ("text_user",))
            elif entry.role == "assistant":
                role_tag = "text_assistant_favorite" if entry.favorite else "text_assistant"
                role_label = "OLLIE ★" if entry.favorite else "OLLIE"
                self.chat_view.insert("end", f"{role_label}\n", ("role_assistant",))
                self.chat_view.insert("end", f"{entry.text}\n\n", (role_tag,))
            else:
                self.chat_view.insert("end", f"{entry.text}\n\n", ("text_system",))
        self.chat_view.configure(state="disabled")
        self.chat_view.see("end")

    def favorite_last_reply(self) -> None:
        entry = self.chat_store.favorite_last("assistant")
        if entry is None:
            self.show_toast("Chưa có câu trả lời Ollie nào để đánh dấu yêu thích.", level="warning")
            return

        self.show_toast("Đã đánh dấu câu trả lời gần nhất là yêu thích.", level="info", duration_ms=2600)
        if self.history_filter == "favorites":
            self._render_history_view(favorites_only=True)

    def show_favorites_only(self) -> None:
        self.history_filter = "favorites"
        self._render_history_view(favorites_only=True)
        self.show_toast("Đang chỉ hiển thị hội thoại yêu thích.", level="info", duration_ms=2200)

    def show_all_history(self) -> None:
        self.history_filter = "all"
        self._render_history_view(favorites_only=False)
        self.show_toast("Đã hiển thị toàn bộ hội thoại.", level="info", duration_ms=2200)

    def export_favorites(self) -> None:
        default_name = "ollie_favorites.txt"
        file_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export Favorites",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=[("Text file", "*.txt")],
        )
        if not file_path:
            return

        try:
            exported = self.chat_store.export_text(Path(file_path), favorites_only=True)
            self.show_toast(f"Đã export favorites: {exported}", level="info", duration_ms=2800)
        except Exception as e:
            self.show_toast(f"Không export được favorites: {e}", level="error")

    def export_history(self) -> None:
        default_name = "ollie_conversation.txt"
        file_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export Conversation",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=[("Text file", "*.txt")],
        )
        if not file_path:
            return

        try:
            exported = self.chat_store.export_text(Path(file_path), favorites_only=False)
            self.show_toast(f"Đã export conversation: {exported}", level="info", duration_ms=2800)
        except Exception as e:
            self.show_toast(f"Không export được lịch sử: {e}", level="error")

    def clear_history(self) -> None:
        if not messagebox.askyesno(
            "Clear Conversation",
            "Bạn có chắc muốn xóa toàn bộ lịch sử hội thoại đã lưu?",
        ):
            return

        self.chat_store.clear()
        self._render_history_view(favorites_only=False)
        self.history_revealed = False
        self.history_frame.pack_forget()
        self.show_toast("Đã xóa lịch sử hội thoại.", level="info", duration_ms=2200)

    def export_history(self) -> None:
        default_name = "ollie_conversation.txt"
        file_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export Conversation",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=[("Text file", "*.txt")],
        )
        if not file_path:
            return

        try:
            exported = self.chat_store.export_text(Path(file_path))
            self.show_toast(f"Đã export: {exported}", level="info", duration_ms=2800)
        except Exception as e:
            self.show_toast(f"Không export được lịch sử: {e}", level="error")

    def _startup_health_check(self) -> None:
        warnings: list[str] = []
        if not self.settings.weather_api_key:
            warnings.append("Thiếu WEATHER_API_KEY (tính năng thời tiết sẽ không hoạt động).")
        if not self.settings.spotify_client_id or not self.settings.spotify_client_secret:
            warnings.append("Spotify chưa cấu hình đầy đủ (sẽ fallback sang web search).")

        if warnings:
            self.show_toast(" | ".join(warnings), level="warning", duration_ms=5000)

    def toggle_voice_capture(self) -> None:
        if self.assistant_worker and self.assistant_worker.is_alive():
            self._set_status("OLLIE đang xử lý câu trả lời. Hãy đợi một chút.", "processing")
            return

        if self.voice_worker and self.voice_worker.is_alive():
            self.stop_listening()
            return

        self.start_listening()

    def start_listening(self) -> None:
        if not _voice_stack_available():
            self.on_voice_failed("Thiếu voice dependency, vui lòng dùng ô nhập văn bản.")
            return

        self._stop_wake_word_listener()

        self.voice_worker = VoiceCaptureWorker(self.event_queue)
        self.visualizer.set_active(True)
        self.mic_button.set_listening(True)
        self.mic_button.set_enabled(True)
        self.voice_hint.configure(text="Listening... OLLIE sẽ tự dừng khi bạn nói xong")
        self._set_status("OLLIE đang nghe bạn nói và sẽ tự dừng khi câu nói kết thúc.", "listening")
        self.voice_worker.start()

    def stop_listening(self) -> None:
        if not self.voice_worker:
            return

        self.voice_hint.configure(text="Đang xử lý giọng nói...")
        self._set_status("Đang xử lý giọng nói vừa thu được.", "processing")
        self.voice_worker.stop()
        self.mic_button.set_enabled(False)

    def on_voice_failed(self, message: str) -> None:
        self.visualizer.set_active(False)
        self.visualizer.set_level(0.0)
        self.mic_button.set_listening(False)
        self.mic_button.set_enabled(True)
        self.voice_hint.configure(text="Tap to speak")
        self._set_status(message, "warning")
        self.show_toast(message, level="warning")
        self.append_system_message(message)
        self.show_manual_input()
        self.voice_worker = None
        if self.wake_word_enabled.get():
            self._start_wake_word_listener()
        if self.conversation_mode:
            self.root.after(FOLLOW_UP_DELAY_MS, self.start_listening)

    def on_voice_transcript(self, transcript: str) -> None:
        self.visualizer.set_active(False)
        self.mic_button.set_listening(False)
        self.mic_button.set_enabled(True)
        self.voice_hint.configure(text="Tap to speak")

        if self.conversation_mode and _should_stop_conversation(transcript):
            self.append_system_message("Đã dừng chế độ hội thoại liên tục.")
            self.conversation_mode = False
            self._set_status("Đã dừng lắng nghe liên tục.", "idle")
            if self.wake_word_enabled.get():
                self._start_wake_word_listener()
            return
        
        # Hiển thị text transcript lên UI
        self.append_message("user", transcript)
        self.append_system_message(f"🎤 Nghe được: \"{transcript}\"")
        
        # Bắt đầu xử lý câu trả lời
        self._set_status("OLLIE đang soạn câu trả lời...", "processing")
        self.voice_worker = None
        self.run_assistant(transcript, speak_response=True)

    def on_runtime_ready(self, backend: str) -> None:
        if self.voice_hint.cget("text") == "Tap to speak":
            self._set_status(f"Voice engine đã sẵn sàng với {backend}.", "idle")
        self.runtime_warmup_worker = None

    def on_runtime_warning(self, message: str) -> None:
        self.append_system_message(f"Warm-up voice engine chưa hoàn tất: {message}")
        self.runtime_warmup_worker = None

    def submit_manual_text(self) -> None:
        text = self.manual_input.get().strip()
        if not text:
            return

        self.conversation_mode = False
        self.manual_input.delete(0, "end")
        self.append_message("user", text)
        self._set_status("OLLIE đang xử lý yêu cầu văn bản...", "processing")
        self.run_assistant(text, speak_response=False)

    def request_stop_music(self) -> None:
        if self.assistant_worker and self.assistant_worker.is_alive():
            self._set_status("OLLIE đang xử lý yêu cầu trước đó. Hãy đợi một chút.", "processing")
            return

        self.append_message("user", "dừng nhạc")
        self._set_status("OLLIE đang dừng nhạc...", "processing")
        self.run_assistant("dừng nhạc", speak_response=False)

    def run_assistant(self, text: str, speak_response: bool) -> None:
        if self.assistant_worker and self.assistant_worker.is_alive():
            self.append_system_message("OLLIE vẫn đang xử lý yêu cầu trước đó.")
            return

        self.assistant_worker = AssistantWorker(
            self.assistant,
            text,
            speak_response,
            self.event_queue,
        )
        self.assistant_worker.start()

    def on_assistant_reply(self, reply: object) -> None:
        if not isinstance(reply, AssistantReply):
            self.on_assistant_error("Không nhận được phản hồi hợp lệ từ hệ thống.")
            return

        self.append_message("assistant", reply.reply_text)
        self._set_music_controls_visible(reply.music_active)
        if reply.status_text and reply.status_text != reply.reply_text:
            if reply.status_text.lower().startswith("lỗi"):
                self.show_toast(reply.status_text, level="error")
            else:
                self.show_toast(reply.status_text, level="info", duration_ms=2600)
            self.append_system_message(reply.status_text)

        if reply.should_exit:
            self._set_status("Session đã kết thúc. Bạn có thể nhấn mic để bắt đầu lại.", "idle")
        else:
            self._set_status("Nhấn vào microphone để tiếp tục trò chuyện.", "idle")

        self.assistant_worker = None
        if reply.should_exit:
            self.conversation_mode = False

        if self.conversation_mode:
            self.root.after(FOLLOW_UP_DELAY_MS, self.start_listening)
        elif self.wake_word_enabled.get():
            self._start_wake_word_listener()

    def on_assistant_error(self, message: str) -> None:
        self.append_system_message(f"OLLIE gặp lỗi khi xử lý: {message}")
        self.show_toast("OLLIE gặp lỗi khi xử lý yêu cầu.", level="error")
        self._set_status("OLLIE gặp lỗi trong lúc xử lý. Hãy thử lại.", "error")
        self.assistant_worker = None
        if self.conversation_mode:
            self.root.after(FOLLOW_UP_DELAY_MS, self.start_listening)
        elif self.wake_word_enabled.get():
            self._start_wake_word_listener()

    def open_settings(self) -> None:
        SettingsDialog(self.root, self._on_settings_saved)

    def _on_settings_saved(self) -> None:
        self.settings = get_settings()
        self.assistant = OllieAssistant(self.settings)
        self.append_system_message("Đã lưu Settings và nạp lại cấu hình.")
        self._set_status("Cấu hình mới đã được áp dụng.", "idle")
        self._start_runtime_warmup()

    def show_diagnostics(self) -> None:
        report = self.assistant.get_diagnostics_report()
        self.reveal_history()

        dialog = tk.Toplevel(self.root)
        dialog.title("Audio Diagnostics")
        dialog.configure(bg=COLORS["bg_alt"])
        dialog.geometry("760x580")
        dialog.transient(self.root)

        viewer = tk.Text(
            dialog,
            bg=COLORS["bg_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            relief="flat",
            wrap="word",
            padx=14,
            pady=14,
            font=("SF Mono", 11),
        )
        viewer.pack(fill="both", expand=True, padx=18, pady=18)
        viewer.insert("1.0", report)
        viewer.configure(state="disabled")

    def show_about(self) -> None:
        messagebox.showinfo(
            "About OLLIE",
            "OLLIE Desktop đã được thiết kế lại theo hướng voice-first.\n"
            "Màn hình chính chỉ giữ microphone trung tâm, visualizer âm thanh và lịch sử hội thoại.",
        )

    def on_close(self) -> None:
        if self.voice_worker and self.voice_worker.is_alive():
            self.voice_worker.stop()
        self._stop_wake_word_listener()
        self.root.destroy()

    def _start_runtime_warmup(self) -> None:
        if self.runtime_warmup_worker and self.runtime_warmup_worker.is_alive():
            return
        self.runtime_warmup_worker = RuntimeWarmupWorker(self.event_queue)
        self.runtime_warmup_worker.start()

    def _set_music_controls_visible(self, visible: bool) -> None:
        if visible and not self.music_controls_visible:
            self.music_controls.pack(pady=(14, 0))
            self.music_controls_visible = True
            return

        if not visible and self.music_controls_visible:
            self.music_controls.pack_forget()
            self.music_controls_visible = False

    def run(self) -> None:
        self.root.mainloop()


def launch_desktop_app() -> int:
    app = OllieDesktopApp()
    app.run()
    return 0
