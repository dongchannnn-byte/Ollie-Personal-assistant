from config import get_settings
from core.brain import Brain


def main() -> int:
    settings = get_settings()
    brain = Brain(
        base_url=settings.ollama_base_url,
        model_name=settings.model_name,
        timeout=settings.ollama_timeout,
    )

    reply = brain.think("Chào bạn, hãy giới thiệu ngắn gọn bằng tiếng Việt.")
    if (
        reply.startswith("Không kết nối được tới Ollama")
        or reply.startswith("Model Ollama")
        or reply.startswith("Ollama đang phản hồi quá lâu")
        or reply.startswith("Não bộ local")
    ):
        print("Thất bại! Lỗi là:", reply)
        return 1

    print("Kết nối thành công! Ollama trả lời:", reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
