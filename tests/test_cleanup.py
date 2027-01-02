import tempfile
import unittest
from pathlib import Path

from dietdrop.cleanup import clean_audio, used_audio


class CleanupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outbox = Path(tmp.name) / "outbox"

    def pack(self, name, transcript="# Transcript\n\n## 逐字稿內容\n\n[00:00] 你好\n"):
        pack = self.outbox / name
        (pack / "media").mkdir(parents=True)
        (pack / "media/audio.m4a").write_bytes(b"x" * 2_000_000)
        (pack / "media/subs.zh.vtt").write_text("WEBVTT", encoding="utf-8")
        (pack / "transcript.md").write_text(transcript, encoding="utf-8")
        return pack

    def trash(self, paths):
        for path in paths:
            path.unlink()

    def test_moves_only_used_audio(self):
        pack = self.pack("影片")
        archived = self.pack("archive/舊影片")
        unfinished = self.pack("沒轉好", "# Transcript\n\nNo transcript has been generated yet.\n")
        self.assertEqual(clean_audio(self.outbox, 0, self.trash), {"count": 2, "mb": 4, "failed": 0})
        for folder in (pack, archived):
            self.assertTrue((folder / "transcript.md").exists())
            self.assertTrue((folder / "media/subs.zh.vtt").exists())
        self.assertTrue((unfinished / "media/audio.m4a").exists())

    def test_keeps_recent_audio(self):
        made = (self.pack("影片") / "transcript.md").stat().st_mtime
        self.assertEqual(used_audio(self.outbox, 30, now=made + 29 * 86400), [])
        self.assertEqual(len(used_audio(self.outbox, 30, now=made + 31 * 86400)), 1)

    def test_does_not_follow_links_out_of_the_folder(self):
        outside = self.pack("../外面")
        (self.outbox).mkdir(parents=True, exist_ok=True)
        (self.outbox / "link").symlink_to(outside)
        self.assertEqual(used_audio(self.outbox, 0), [])

    def test_reports_files_that_could_not_be_moved(self):
        self.pack("影片")
        self.assertEqual(clean_audio(self.outbox, 0, lambda paths: None), {"count": 0, "mb": 0, "failed": 1})


if __name__ == "__main__":
    unittest.main()
