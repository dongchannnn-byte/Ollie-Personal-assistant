import asyncio
import re

import requests


_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]",
    flags=re.UNICODE,
)


class Brain:
    def __init__(self, base_url: str, model_name: str, timeout: int):
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout = timeout
        self.session = requests.Session()

    def think(self, user_text: str) -> str:
        return self._think_sync(user_text)

    async def think_async(self, user_text: str) -> str:
        return await asyncio.to_thread(self._think_sync, user_text)

    def _think_sync(self, user_text: str) -> str:
        try:
            response = self.session.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "stream": False,
                    "keep_alive": "15m",
                    "options": {
                        "temperature": 0.35,
                        "num_predict": 300,
                    },
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Bạn là trợ lý giọng nói tên Ollie. "
                                "Trả lời ngắn gọn, tự nhiên, lịch sự bằng tiếng Việt. "
                                "Không dùng emoji, biểu tượng trang trí, hay ký tự cảm xúc."
                            ),
                        },
                        {"role": "user", "content": user_text},
                    ],
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            text = str(data.get("message", {}).get("content") or "").strip()
            return self._sanitize_response_text(text) or "Mình chưa có câu trả lời phù hợp."
        except Exception as e:
            print(f"Brain error: {e}")
            return self._format_error_message(e)

    def _sanitize_response_text(self, text: str) -> str:
        cleaned = _EMOJI_PATTERN.sub("", text)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _format_error_message(self, error: Exception) -> str:
        message = str(error)
        normalized = message.upper()

        if "MODEL" in normalized and "NOT FOUND" in normalized:
            return (
                f"Model Ollama {self.model_name} chưa có trên máy. "
                "Hãy pull model này rồi thử lại."
            )

        if (
            "CONNECTION" in normalized
            or "REFUSED" in normalized
            or "FAILED TO ESTABLISH" in normalized
        ):
            return (
                f"Không kết nối được tới Ollama tại {self.base_url}. "
                "Hãy kiểm tra Ollama đã chạy chưa."
            )

        if "TIMEOUT" in normalized or "TIMED OUT" in normalized:
            return (
                f"Ollama đang phản hồi quá lâu với model {self.model_name}. "
                "Hãy thử lại sau khi model tải xong."
            )

        return f"Não bộ local đang bị nhiễu sóng khi gọi {self.model_name}."
