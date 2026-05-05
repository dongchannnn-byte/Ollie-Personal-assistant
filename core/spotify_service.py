from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
import subprocess
import time
import unicodedata
from urllib.parse import quote
import webbrowser

try:
    import spotipy
    from spotipy.exceptions import SpotifyException
    from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth
except ImportError:  # pragma: no cover - optional dependency at runtime
    spotipy = None
    SpotifyException = None
    SpotifyClientCredentials = None
    SpotifyOAuth = None

from config import Settings

SPOTIFY_SCOPES = "user-read-playback-state user-modify-playback-state"
SPOTIFY_WEB_PLAYER_URL = "https://open.spotify.com/"
SPOTIFY_MARKET = "VN"
DEVICE_BOOT_WAIT_SECONDS = 2.0


@dataclass(frozen=True)
class PlaybackAttempt:
    started: bool
    reason: str | None = None
    device_name: str | None = None


class SpotifyService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._cache_path = Path.home() / ".ollie_spotify_cache"
        self._public_client_cache = None
        self._private_client_cache = None
        self._last_lookup_error: str | None = None
        self.last_playback_started = False

    @property
    def search_ready(self) -> bool:
        return bool(
            spotipy is not None
            and self.settings.spotify_client_id
            and self.settings.spotify_client_secret
        )

    @property
    def playback_ready(self) -> bool:
        return self.search_ready and SpotifyOAuth is not None

    def play_query(self, query: str) -> str:
        normalized = query.strip()
        self._last_lookup_error = None
        self.last_playback_started = False
        if not normalized:
            return "Mình chưa nghe rõ tên bài hát hay nghệ sĩ cần phát."

        if not self.search_ready:
            url = self._search_url(normalized)
            self._open_url(url)
            return (
                "Spotify API chưa cấu hình nên mình đã mở trang tìm kiếm Spotify cho "
                f"{normalized}."
            )

        public_client = self._public_client()
        if public_client is None:
            url = self._search_url(normalized)
            self._open_url(url)
            return (
                "Mình không kết nối được Spotify API nên đã mở trang tìm kiếm Spotify cho "
                f"{normalized}."
            )

        artist, artist_score = self._search_artist(public_client, normalized)
        track, track_score = self._search_track(public_client, normalized)

        if track and track_score >= artist_score:
            return self._handle_track(track)
        if artist:
            return self._handle_artist(public_client, artist)
        if track:
            return self._handle_track(track)

        url = self._search_url(normalized)
        self._open_url(url)
        if self._last_lookup_error == "premium_required":
            return (
                f"Spotify cần gói Premium cho chủ sở hữu app nên mình đã mở trang tìm kiếm cho "
                f"{normalized}."
            )
        if self._last_lookup_error == "auth_required":
            return (
                f"Spotify cần xác thực lại nên mình đã mở trang tìm kiếm cho {normalized}. "
                "Bạn hãy đăng nhập/xác nhận một lần rồi nói lại."
            )
        if self._last_lookup_error == "spotify_error":
            return (
                f"Spotify đang phản hồi chưa ổn định nên mình đã mở trang tìm kiếm cho "
                f"{normalized}."
            )
        return f"Không tìm thấy kết quả Spotify rõ ràng, mình đã mở trang tìm kiếm cho {normalized}."

    async def play_query_async(self, query: str) -> str:
        return await asyncio.to_thread(self.play_query, query)

    def pause_playback(self) -> None:
        private_client = self._private_client(open_browser=False)
        if private_client is None:
            self.last_playback_started = False
            return
        try:
            private_client.pause_playback()
        except Exception:
            return
        finally:
            self.last_playback_started = False

    async def pause_playback_async(self) -> None:
        await asyncio.to_thread(self.pause_playback)

    def get_runtime_status(self) -> dict[str, object]:
        public_client = self._public_client()
        private_client = self._private_client(open_browser=False)
        devices: list[dict[str, object]] = []
        note = "ready"

        if not self.search_ready:
            note = "missing_credentials"
        elif public_client is None:
            note = "public_api_error"
        elif not self.playback_ready:
            note = "playback_unavailable"
        elif private_client is None:
            note = "auth_required"
        else:
            try:
                devices = private_client.devices().get("devices", [])
                if not devices:
                    note = "no_active_device"
            except Exception as e:
                note = self._map_error_reason(e)

        return {
            "search_ready": self.search_ready,
            "playback_ready": self.playback_ready,
            "public_api_ready": public_client is not None,
            "private_api_ready": private_client is not None,
            "device_count": len(devices),
            "device_names": ", ".join(str(device.get("name")) for device in devices) or "none",
            "note": note,
        }

    def _handle_artist(self, public_client, artist: dict[str, object]) -> str:
        artist_name = str(artist["name"])
        artist_url = str(artist["external_urls"]["spotify"])
        tracks = self._search_artist_tracks(public_client, artist)
        top_tracks = [track for track in tracks if track.get("uri")]
        uris = [str(track["uri"]) for track in top_tracks[:5]]
        attempt = self._start_playback(uris)

        if attempt.started:
            self.last_playback_started = True
            device_suffix = f" trên {attempt.device_name}" if attempt.device_name else ""
            return f"Đang phát danh sách nổi bật của {artist_name} trên Spotify{device_suffix}."

        self._open_url(artist_url)
        recommendations = ", ".join(str(track["name"]) for track in top_tracks[:3])
        if attempt.reason == "auth_required":
            return (
                f"Mình đã tìm thấy {artist_name}, nhưng Spotify playback chưa được xác thực. "
                "Mình đã mở trang Spotify, bạn hãy đăng nhập/xác nhận một lần rồi nói lại."
            )
        if attempt.reason == "no_device":
            if recommendations:
                return (
                    f"Mình đã mở Spotify cho {artist_name}. Hãy mở Spotify Web Player hoặc app "
                    f"Spotify một lần để tạo thiết bị phát. Gợi ý nổi bật: {recommendations}."
                )
            return (
                f"Mình đã mở Spotify cho {artist_name}. Hãy mở Spotify Web Player hoặc app "
                "Spotify một lần để tạo thiết bị phát."
            )
        if attempt.reason == "premium_required":
            return (
                f"Mình đã mở Spotify cho {artist_name}. Tài khoản Spotify hiện tại chưa cho phép "
                "điều khiển playback qua API."
            )
        if recommendations:
            return f"Đã mở Spotify cho {artist_name}. Gợi ý nổi bật: {recommendations}."
        return f"Đã mở Spotify cho {artist_name}."

    def _handle_track(self, track: dict[str, object]) -> str:
        track_name = str(track["name"])
        artist_names = ", ".join(str(artist["name"]) for artist in track.get("artists", []))
        track_url = str(track["external_urls"]["spotify"])
        attempt = self._start_playback([str(track["uri"])] if track.get("uri") else [])

        if attempt.started:
            self.last_playback_started = True
            device_suffix = f" trên {attempt.device_name}" if attempt.device_name else ""
            return f"Đang phát {track_name} của {artist_names} trên Spotify{device_suffix}."

        self._open_url(track_url)
        if attempt.reason == "auth_required":
            return (
                f"Mình đã tìm thấy bài {track_name}, nhưng Spotify playback chưa được xác thực. "
                "Mình đã mở trang Spotify, bạn hãy đăng nhập/xác nhận một lần rồi nói lại."
            )
        if attempt.reason == "no_device":
            return (
                f"Mình đã mở Spotify cho bài {track_name} của {artist_names}. Hãy mở Spotify "
                "Web Player hoặc app Spotify một lần để tạo thiết bị phát."
            )
        if attempt.reason == "premium_required":
            return (
                f"Mình đã mở Spotify cho bài {track_name} của {artist_names}. Tài khoản Spotify "
                "hiện tại chưa cho phép điều khiển playback qua API."
            )
        return f"Đã mở Spotify cho bài {track_name} của {artist_names}."

    def _public_client(self):
        if not self.search_ready or SpotifyClientCredentials is None:
            return None
        if self._public_client_cache is not None:
            return self._public_client_cache
        try:
            auth_manager = SpotifyClientCredentials(
                client_id=self.settings.spotify_client_id,
                client_secret=self.settings.spotify_client_secret,
            )
            self._public_client_cache = spotipy.Spotify(auth_manager=auth_manager)
            return self._public_client_cache
        except Exception:
            return None

    def _private_client(self, *, open_browser: bool):
        if not self.playback_ready:
            return None
        if self._private_client_cache is not None:
            return self._private_client_cache

        try:
            auth_manager = SpotifyOAuth(
                client_id=self.settings.spotify_client_id,
                client_secret=self.settings.spotify_client_secret,
                redirect_uri=self.settings.spotify_redirect_uri,
                scope=SPOTIFY_SCOPES,
                cache_path=str(self._cache_path),
                open_browser=open_browser,
            )
            self._private_client_cache = spotipy.Spotify(auth_manager=auth_manager)
            return self._private_client_cache
        except Exception:
            return None

    def _start_playback(self, uris: list[str]) -> PlaybackAttempt:
        if not uris:
            return PlaybackAttempt(False, "missing_content")

        private_client = self._private_client(open_browser=True)
        if private_client is None:
            return PlaybackAttempt(False, "auth_required")

        try:
            device = self._select_device(private_client)
        except Exception as e:
            return PlaybackAttempt(False, self._map_error_reason(e))

        if device is None:
            self._warm_playback_device()
            private_client = self._private_client(open_browser=False) or private_client
            try:
                device = self._select_device(private_client)
            except Exception as e:
                return PlaybackAttempt(False, self._map_error_reason(e))
            if device is None:
                return PlaybackAttempt(False, "no_device")

        try:
            private_client.start_playback(device_id=str(device["id"]), uris=uris)
            return PlaybackAttempt(True, device_name=str(device.get("name") or "Spotify"))
        except Exception as e:
            return PlaybackAttempt(False, self._map_error_reason(e))

    def _select_device(self, private_client) -> dict[str, object] | None:
        devices = private_client.devices().get("devices", [])
        active_device = next(
            (item for item in devices if item.get("is_active") and not item.get("is_restricted")),
            None,
        )
        if active_device:
            return active_device
        return next((item for item in devices if not item.get("is_restricted")), None)

    def _search_artist(self, client, query: str) -> tuple[dict[str, object] | None, int]:
        best_artist: dict[str, object] | None = None
        best_score = 0

        for variant in self._query_variants(query):
            try:
                results = self._spotify_call(
                    client.search,
                    q=f"artist:{variant}",
                    type="artist",
                    limit=1,
                    market=SPOTIFY_MARKET,
                )
            except Exception as e:
                self._last_lookup_error = self._map_error_reason(e)
                continue
            artists = results.get("artists", {}).get("items", [])
            for artist in artists:
                score = self._match_score(query, str(artist.get("name") or ""))
                if score > best_score:
                    best_artist = artist
                    best_score = score

        return best_artist, best_score

    def _search_track(self, client, query: str) -> tuple[dict[str, object] | None, int]:
        best_track: dict[str, object] | None = None
        best_score = 0

        for variant in self._query_variants(query):
            try:
                results = self._spotify_call(
                    client.search,
                    q=variant,
                    type="track",
                    limit=1,
                    market=SPOTIFY_MARKET,
                )
            except Exception as e:
                self._last_lookup_error = self._map_error_reason(e)
                continue
            tracks = results.get("tracks", {}).get("items", [])
            for track in tracks:
                score = self._match_score(query, str(track.get("name") or ""))
                if score > best_score:
                    best_track = track
                    best_score = score

        return best_track, best_score

    def _search_artist_tracks(self, client, artist: dict[str, object]) -> list[dict[str, object]]:
        artist_name = str(artist.get("name") or "").strip()
        artist_id = str(artist.get("id") or "").strip()
        if not artist_name:
            return []

        for variant in self._query_variants(artist_name):
            try:
                results = self._spotify_call(
                    client.search,
                    q=f'artist:"{variant}"',
                    type="track",
                    limit=10,
                    market=SPOTIFY_MARKET,
                )
            except Exception as e:
                self._last_lookup_error = self._map_error_reason(e)
                continue

            tracks = results.get("tracks", {}).get("items", [])
            exact_by_id = [
                track
                for track in tracks
                if any(
                    str(artist_meta.get("id") or "") == artist_id
                    for artist_meta in track.get("artists", [])
                )
            ]
            if exact_by_id:
                return exact_by_id

            normalized_artist = artist_name.casefold()
            exact_by_name = [
                track
                for track in tracks
                if any(
                    str(artist_meta.get("name") or "").casefold() == normalized_artist
                    for artist_meta in track.get("artists", [])
                )
            ]
            if exact_by_name:
                return exact_by_name
            if tracks:
                return tracks

        return []

    def _search_url(self, query: str) -> str:
        return f"https://open.spotify.com/search/{quote(query)}"

    def _warm_playback_device(self) -> None:
        self._open_url(SPOTIFY_WEB_PLAYER_URL)
        time.sleep(DEVICE_BOOT_WAIT_SECONDS)

    def _query_variants(self, query: str) -> list[str]:
        candidates = [query.strip()]
        accentless = self._strip_accents(query).strip()
        compact = " ".join(query.replace(".", " ").replace("-", " ").split())
        for item in (accentless, compact, self._strip_accents(compact).strip()):
            if item and all(existing.casefold() != item.casefold() for existing in candidates):
                candidates.append(item)
        return candidates

    def _match_score(self, query: str, candidate: str) -> int:
        normalized_query = self._normalize_lookup_text(query)
        normalized_candidate = self._normalize_lookup_text(candidate)

        if not normalized_query or not normalized_candidate:
            return 0
        if normalized_query == normalized_candidate:
            return 100
        if normalized_query in normalized_candidate:
            return 90
        if normalized_candidate in normalized_query:
            return 80

        query_tokens = set(normalized_query.split())
        candidate_tokens = set(normalized_candidate.split())
        if query_tokens and query_tokens.issubset(candidate_tokens):
            return 70

        return 0

    def _normalize_lookup_text(self, text: str) -> str:
        normalized = self._strip_accents(text).casefold()
        cleaned = "".join(char if char.isalnum() or char.isspace() else " " for char in normalized)
        return " ".join(cleaned.split())

    def _spotify_call(self, func, /, **kwargs):
        last_error = None
        for attempt in range(2):
            try:
                return func(**kwargs)
            except Exception as e:
                last_error = e
                if attempt == 1 or self._map_error_reason(e) != "spotify_error":
                    raise
                time.sleep(0.35 * (attempt + 1))
        raise last_error  # pragma: no cover

    def _strip_accents(self, text: str) -> str:
        normalized = unicodedata.normalize("NFD", text)
        stripped = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
        return stripped.replace("đ", "d").replace("Đ", "D")

    def _map_error_reason(self, error: Exception) -> str:
        message = str(error).lower()

        if SpotifyException is not None and isinstance(error, SpotifyException):
            if error.http_status == 401:
                return "auth_required"
            if error.http_status == 403:
                # User not registered or app not authorized
                if "not registered" in message or "permission" in message:
                    return "auth_required"
                if "premium" in message:
                    return "premium_required"
                return "auth_required"  # Default 403 → auth_required
            if error.http_status == 404 and "device" in message:
                return "no_device"

        if "authorization" in message or "token" in message or "unauthorized" in message or "not registered" in message:
            return "auth_required"
        if "premium" in message:
            return "premium_required"
        if "no active device" in message or "device" in message:
            return "no_device"
        return "spotify_error"

    def _open_url(self, url: str) -> None:
        try:
            subprocess.run(["open", url], check=True)
            return
        except Exception:
            webbrowser.open(url)
