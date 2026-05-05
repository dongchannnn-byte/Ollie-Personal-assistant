from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ChatEntry:
    role: str
    text: str
    timestamp: float
    favorite: bool = False


class ChatStore:
    """Persist chat history as JSONL in user home directory."""

    def __init__(self, file_path: Path | None = None):
        self.file_path = file_path or (Path.home() / ".ollie_chat_history.jsonl")

    def append(self, role: str, text: str, *, favorite: bool = False) -> None:
        text = text.strip()
        if not text:
            return

        entry = {
            "role": role,
            "text": text,
            "timestamp": time.time(),
            "favorite": favorite,
        }
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with self.file_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_recent(self, limit: int = 80, *, favorites_only: bool = False) -> list[ChatEntry]:
        if not self.file_path.exists():
            return []

        result: list[ChatEntry] = []
        for line in self.file_path.read_text(encoding="utf-8").splitlines():
            try:
                obj = json.loads(line)
                role = str(obj.get("role") or "system")
                text = str(obj.get("text") or "").strip()
                timestamp = float(obj.get("timestamp") or 0.0)
                favorite = bool(obj.get("favorite") or False)
                if text:
                    entry = ChatEntry(role=role, text=text, timestamp=timestamp, favorite=favorite)
                    if not favorites_only or entry.favorite:
                        result.append(entry)
            except Exception:
                continue
        if limit > 0:
            return result[-limit:]
        return result

    def load_favorites(self) -> list[ChatEntry]:
        return self.load_recent(limit=0, favorites_only=True)

    def clear(self) -> None:
        if self.file_path.exists():
            self.file_path.unlink(missing_ok=True)

    def export_text(self, destination: Path, *, favorites_only: bool = False) -> Path:
        history = self.load_recent(limit=0, favorites_only=favorites_only)
        lines: list[str] = []
        for item in history:
            role = item.role.upper()
            favorite_marker = " ★" if item.favorite else ""
            lines.append(f"[{role}{favorite_marker}] {item.text}")

        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return destination

    def favorite_last(self, role: str = "assistant") -> ChatEntry | None:
        if not self.file_path.exists():
            return None

        entries = self._read_entries()
        for index in range(len(entries) - 1, -1, -1):
            if entries[index].role == role:
                if entries[index].favorite:
                    return entries[index]
                entries[index] = ChatEntry(
                    role=entries[index].role,
                    text=entries[index].text,
                    timestamp=entries[index].timestamp,
                    favorite=True,
                )
                self._write_entries(entries)
                return entries[index]
        return None

    def _read_entries(self) -> list[ChatEntry]:
        if not self.file_path.exists():
            return []

        entries: list[ChatEntry] = []
        for line in self.file_path.read_text(encoding="utf-8").splitlines():
            try:
                obj = json.loads(line)
                entries.append(
                    ChatEntry(
                        role=str(obj.get("role") or "system"),
                        text=str(obj.get("text") or "").strip(),
                        timestamp=float(obj.get("timestamp") or 0.0),
                        favorite=bool(obj.get("favorite") or False),
                    )
                )
            except Exception:
                continue
        return entries

    def _write_entries(self, entries: list[ChatEntry]) -> None:
        lines = []
        for entry in entries:
            lines.append(
                json.dumps(
                    {
                        "role": entry.role,
                        "text": entry.text,
                        "timestamp": entry.timestamp,
                        "favorite": entry.favorite,
                    },
                    ensure_ascii=False,
                )
            )
        self.file_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
