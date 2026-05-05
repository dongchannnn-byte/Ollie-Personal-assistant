import tempfile
import unittest
from pathlib import Path

from core.chat_store import ChatStore


class ChatStoreTests(unittest.TestCase):
    def test_append_load_and_favorite_last(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ChatStore(Path(tmpdir) / "history.jsonl")
            store.append("user", "xin chao")
            store.append("assistant", "hello")
            store.append("assistant", "goodbye")

            favorite = store.favorite_last("assistant")
            self.assertIsNotNone(favorite)
            self.assertEqual(favorite.text, "goodbye")
            self.assertTrue(favorite.favorite)

            history = store.load_recent(limit=10)
            self.assertEqual(len(history), 3)
            self.assertFalse(history[0].favorite)
            self.assertFalse(history[1].favorite)
            self.assertTrue(history[2].favorite)

            favorites = store.load_favorites()
            self.assertEqual(len(favorites), 1)
            self.assertEqual(favorites[0].text, "goodbye")

    def test_export_text_filters_favorites(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ChatStore(Path(tmpdir) / "history.jsonl")
            store.append("user", "xin chao")
            store.append("assistant", "reply one")
            store.append("assistant", "reply two")
            store.favorite_last("assistant")

            all_export = store.export_text(Path(tmpdir) / "all.txt")
            fav_export = store.export_text(Path(tmpdir) / "fav.txt", favorites_only=True)

            self.assertIn("[USER] xin chao", all_export.read_text(encoding="utf-8"))
            self.assertIn("[ASSISTANT] reply one", all_export.read_text(encoding="utf-8"))
            self.assertIn("[ASSISTANT ★] reply two", all_export.read_text(encoding="utf-8"))
            self.assertNotIn("reply one", fav_export.read_text(encoding="utf-8"))
            self.assertIn("[ASSISTANT ★] reply two", fav_export.read_text(encoding="utf-8"))

    def test_clear_removes_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "history.jsonl"
            store = ChatStore(path)
            store.append("user", "hello")
            self.assertTrue(path.exists())
            store.clear()
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
