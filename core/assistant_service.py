import asyncio
import inspect
from dataclasses import dataclass

import pygame

from config import Settings
from core.brain import Brain
from core.commands import parse_rule_command
from core.diagnostics import collect_runtime_diagnostics, format_runtime_diagnostics
from core.skills import Skills
from core.speaking import Mouth


@dataclass
class AssistantReply:
    user_text: str
    reply_text: str
    intent: str
    status_text: str | None = None
    should_exit: bool = False
    music_active: bool = False


class OllieAssistant:
    def __init__(
        self,
        settings: Settings,
        *,
        brain: Brain | None = None,
        skills: Skills | None = None,
        mouth: Mouth | None = None,
    ):
        self.settings = settings
        self.mouth = mouth or Mouth(preferred_voice=settings.say_voice)
        self.skills = skills or Skills(settings)
        self.brain = brain or Brain(
            base_url=settings.ollama_base_url,
            model_name=settings.model_name,
            timeout=settings.ollama_timeout,
        )

    def ensure_music_ready(self) -> tuple[bool, str | None]:
        if pygame.mixer.get_init():
            return True, None

        try:
            pygame.mixer.init()
            return True, None
        except pygame.error as e:
            return False, f"Không thể khởi tạo âm thanh phát nhạc: {e}"

    def process_text(self, user_text: str, *, speak_response: bool = False) -> AssistantReply:
        clean_text = user_text.strip()
        if not clean_text:
            return AssistantReply(
                user_text=user_text,
                reply_text="Mình chưa nhận được nội dung nào.",
                intent="empty",
                music_active=self.skills.music_active,
            )

        command = parse_rule_command(clean_text)
        if command:
            intent = str(command["intent"])

            if intent == "exit":
                self.skills.stop_music()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text="Tạm biệt bạn, hẹn gặp lại!",
                    intent=intent,
                    should_exit=True,
                    music_active=False,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "help":
                report = self.get_help_report()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=report,
                    intent=intent,
                    status_text=report,
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "test_mic":
                report = self._run_mic_test()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=report,
                    intent=intent,
                    status_text=report,
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "test_speaker":
                report = self._run_speaker_test()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=report,
                    intent=intent,
                    status_text=report,
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "test_ollama":
                report = self._run_ollama_test()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=report,
                    intent=intent,
                    status_text=report,
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "stop_music":
                status = self.skills.stop_music()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=status,
                    intent=intent,
                    status_text=self._status_for_reply(intent, status),
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "status":
                report = self.get_status_report()
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=report,
                    intent=intent,
                    status_text=report,
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "play_music":
                query = command.get("query")
                if not query:
                    ready, audio_message = self.ensure_music_ready()
                    if not ready:
                        reply = AssistantReply(
                            user_text=clean_text,
                            reply_text=audio_message or "Không thể phát nhạc lúc này.",
                            intent=intent,
                            status_text=audio_message,
                            music_active=self.skills.music_active,
                        )
                        self._maybe_speak(reply, speak_response)
                        return reply

                if query:
                    status = self._call_service(
                        self.skills,
                        async_name="play_music_async",
                        sync_name="play_music",
                        song_index=None,
                        query=str(query),
                    )
                else:
                    status = self._call_service(
                        self.skills,
                        async_name="play_music_async",
                        sync_name="play_music",
                        song_index=command.get("song_index"),
                        query=None,
                    )
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=status,
                    intent=intent,
                    status_text=self._status_for_reply(intent, status),
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

            if intent == "weather":
                weather_info = self._call_service(
                    self.skills,
                    async_name="get_weather_async",
                    sync_name="get_weather",
                    city=str(command["city"]),
                )
                reply = AssistantReply(
                    user_text=clean_text,
                    reply_text=weather_info,
                    intent=intent,
                    status_text=self._status_for_reply(intent, weather_info),
                    music_active=self.skills.music_active,
                )
                self._maybe_speak(reply, speak_response)
                return reply

        ai_response = self._call_service(
            self.brain,
            async_name="think_async",
            sync_name="think",
            args=(clean_text,),
        )
        reply = AssistantReply(
            user_text=clean_text,
            reply_text=ai_response,
            intent="chat",
            status_text=self._status_for_reply("chat", ai_response),
            music_active=self.skills.music_active,
        )
        self._maybe_speak(reply, speak_response)
        return reply

    def get_status_overview(self) -> dict[str, str]:
        music_files = self.skills._scan_music()
        return {
            "Ollama": self.settings.ollama_base_url,
            "Model": self.settings.model_name,
            "Whisper": self.settings.whisper_model,
            "Weather": "Ready" if self.settings.weather_api_key else "Missing key",
            "Spotify": "Ready" if self.settings.spotify_client_id else "Search URL fallback",
            "Music": f"{len(music_files)} files",
            "Audio Output": "Ready" if pygame.mixer.get_init() else "Standby",
        }

    def get_status_report(self) -> str:
        overview = self.get_status_overview()
        lines = ["Trạng thái hệ thống:"]
        for label in ("Ollama", "Model", "Whisper", "Weather", "Spotify", "Music", "Audio Output"):
            lines.append(f"- {label}: {overview[label]}")
        return "\n".join(lines)

    def get_help_report(self) -> str:
        return "\n".join(
            [
                "OLLIE có thể làm:",
                "- Chat tự nhiên bằng tiếng Việt.",
                "- Bật hoặc dừng nhạc bằng câu lệnh như 'bật nhạc bài 1'.",
                "- Tìm và phát nhạc Spotify theo tên bài hoặc ca sĩ.",
                "- Hỏi thời tiết theo thành phố.",
                "- Kiểm tra trạng thái hệ thống.",
                "- Dừng app bằng 'tạm biệt'.",
            ]
        )

    def _run_mic_test(self) -> str:
        ear = self._build_ear()
        if ear.is_available:
            message = ear.startup_message or "Microphone sẵn sàng."
            return f"Kiểm tra microphone: OK - {message}"

        message = ear.error_message or "Không thể khởi tạo microphone mặc định."
        return f"Kiểm tra microphone: FAIL - {message}"

    def _run_speaker_test(self) -> str:
        self.mouth.speak("Đây là âm thanh thử nghiệm từ OLLIE.")
        return "Kiểm tra loa: OK - Tôi đã phát âm thanh thử nghiệm."

    def _run_ollama_test(self) -> str:
        diagnostics = collect_runtime_diagnostics(self.settings)
        if diagnostics["ollama_ready"]:
            return f"Kiểm tra Ollama: OK - {diagnostics['ollama_message']}"
        return f"Kiểm tra Ollama: FAIL - {diagnostics['ollama_message']}"

    def _build_ear(self):
        from core.hearing import Ear

        return Ear()

    def get_diagnostics_report(self) -> str:
        diagnostics = collect_runtime_diagnostics(self.settings)
        return format_runtime_diagnostics(diagnostics)

    def _maybe_speak(self, reply: AssistantReply, speak_response: bool) -> None:
        if speak_response:
            self.mouth.speak(reply.reply_text)

    def _call_service(self, service: object, *, async_name: str, sync_name: str, args: tuple = (), **kwargs):
        async_method = getattr(service, async_name, None)
        if callable(async_method):
            result = async_method(*args, **kwargs)
            if inspect.isawaitable(result):
                return asyncio.run(result)
            return result

        sync_method = getattr(service, sync_name)
        return sync_method(*args, **kwargs)

    def _status_for_reply(self, intent: str, reply_text: str) -> str | None:
        normalized = reply_text.strip().lower()

        if not normalized:
            return None

        if intent == "weather":
            if any(
                marker in normalized
                for marker in (
                    "chưa cấu hình",
                    "không thể kết nối",
                    "không tìm thấy",
                )
            ):
                return f"Lỗi thời tiết: {reply_text}"
            return None

        if intent == "play_music":
            if any(
                marker in normalized
                for marker in (
                    "không kết nối",
                    "chưa được xác thực",
                    "không tìm thấy",
                    "chưa cấu hình",
                    "không thể",
                )
            ):
                return f"Lỗi Spotify: {reply_text}"
            return None

        if intent == "chat":
            if any(
                marker in normalized
                for marker in (
                    "không kết nối được tới ollama",
                    "model ollama",
                    "phản hồi quá lâu",
                    "não bộ local đang bị nhiễu sóng",
                )
            ):
                return f"Lỗi Ollama: {reply_text}"
            return None

        if intent == "stop_music" and "đã tắt nhạc" in normalized:
            return None

        return None
