try:
    import speech_recognition as sr
except ImportError:  # pragma: no cover - optional dependency at runtime
    sr = None

from config import get_settings
from core.runtime_tools import ensure_runtime_tools_on_path
from core.transcriber import get_transcriber

ensure_runtime_tools_on_path()


class Ear:
    def __init__(self):
        self.recognizer = sr.Recognizer() if sr is not None else None
        self.microphone = None
        self.error_message = None
        self.startup_message = None
        self.selected_device_index = None
        self.selected_device_name = "Default Microphone"
        self.settings = get_settings()

        self._initialize_microphone()

    @property
    def is_available(self) -> bool:
        return self.microphone is not None

    def _initialize_microphone(self) -> None:
        if sr is None:
            self.error_message = "Thiếu thư viện SpeechRecognition nên không thể dùng microphone."
            return

        try:
            self.microphone = sr.Microphone()
            transcriber = get_transcriber(self.settings)
            backend = transcriber.describe()
            self.startup_message = f"Đang dùng microphone mặc định của laptop với {backend}."
            self.error_message = None
        except ModuleNotFoundError as e:
            if e.name == "distutils":
                self.error_message = (
                    "Thiếu setuptools/distutils nên không thể khởi tạo microphone."
                )
                return
            self.error_message = "Không thể khởi tạo microphone mặc định."
        except OSError:
            self.error_message = "Không thể khởi tạo microphone mặc định."
        except Exception:
            self.error_message = "Không thể khởi tạo microphone mặc định."

    def listen(self):
        """Thu âm và chuyển đổi thành văn bản tiếng Việt."""
        if sr is None or not self.microphone or self.recognizer is None:
            return None

        print("OLLIE đang nghe... (hãy nói khi sẵn sàng)", end="\r")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
            try:
                # timeout: chờ bắt đầu nghe trong thời gian ngắn để phản hồi nhanh hơn
                # phrase_time_limit: ghi âm tối đa cho một câu nói ngắn
                audio = self.recognizer.listen(
                    source,
                    timeout=8,
                    phrase_time_limit=12,
                )
                
                print("\nOLLIE đang xử lý giọng nói...", end="\r")
                
                transcriber = get_transcriber(self.settings)
                if transcriber.is_available:
                    text = transcriber.transcribe_wav_bytes(audio.get_wav_data())
                else:
                    text = self.recognizer.recognize_google(audio, language="vi-VN")
                
                if not text:
                    print("\nOLLIE không nghe rõ bạn nói gì.")
                    return None
                
                print(f"\nBạn nói: {text}")
                return text.lower()
            except sr.WaitTimeoutError:
                print("\nOLLIE chờ quá lâu không nghe thấy gì. Hãy nói lớn hơn hoặc thử lại.")
                return None
            except sr.UnknownValueError:
                print("\nOLLIE không nghe rõ bạn nói gì.")
                return None
            except sr.RequestError:
                print("\nLỗi kết nối dịch vụ nhận dạng giọng nói.")
                return None
            except OSError as e:
                print(f"\nThiếu công cụ hệ thống để xử lý âm thanh: {e}")
                return None
            except RuntimeError as e:
                print(f"\nLỗi module STT local: {e}")
                return None
            except Exception as e:
                print(f"\nLỗi không xác định khi xử lý giọng nói: {e}")
                return None
