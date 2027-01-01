from pathlib import Path
import tempfile
import unittest

from md_inbox_app.cli import (
    archive_processed_sources,
    build_latest_pack,
    build_video_url_pack,
    clean_outbox,
    convert_latest,
    import_all,
    local_ai_status,
    refresh_latest,
)


class StubSummarizer:
    def summarize(self, _content: str) -> tuple[str, str, str]:
        return "Local summary.", "rough_local", "qwen3.5:4b"


class CliTests(unittest.TestCase):
    def test_convert_latest_processes_newest_file_from_watch_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "watch"
            outbox = root / "outbox"
            inbox = root / "inbox"
            watch.mkdir()
            older = watch / "older.txt"
            latest = watch / "latest.txt"
            older.write_text("older", encoding="utf-8")
            latest.write_text("latest", encoding="utf-8")

            result = convert_latest(watch=watch, outbox=outbox, obsidian_inbox=inbox)

            self.assertEqual(result["source"], str(latest))
            self.assertEqual(result["status"], "converted")
            self.assertEqual(result["summary_status"], "pending_manual_refresh")
            self.assertTrue(Path(result["output_path"]).exists())

    def test_build_latest_pack_processes_newest_file_from_watch_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "watch"
            outbox = root / "outbox"
            watch.mkdir()
            (watch / "old.txt").write_text("old", encoding="utf-8")
            latest = watch / "new.txt"
            latest.write_text("# New\n\nContent for analysis.", encoding="utf-8")

            result = build_latest_pack(watch=watch, outbox=outbox)

            self.assertEqual(result["source"], str(latest))
            self.assertEqual(result["status"], "analysis_pack_ready")
            self.assertTrue(Path(result["brief_path"]).exists())
            self.assertTrue(Path(result["ask_path"]).exists())

    def test_build_latest_pack_ignores_hidden_system_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "watch"
            outbox = root / "outbox"
            watch.mkdir()
            real_source = watch / "real.txt"
            hidden_source = watch / ".DS_Store"
            real_source.write_text("real content", encoding="utf-8")
            hidden_source.write_bytes(b"system file")

            result = build_latest_pack(watch=watch, outbox=outbox)

            self.assertEqual(result["source"], str(real_source))

    def test_import_all_copies_markdown_files_to_obsidian_inbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outbox = root / "outbox"
            inbox = root / "inbox"
            outbox.mkdir()
            (outbox / "a.md").write_text("# A", encoding="utf-8")
            (outbox / "ignore.txt").write_text("ignore", encoding="utf-8")

            result = import_all(outbox=outbox, obsidian_inbox=inbox)

            self.assertEqual(result["count"], 1)
            self.assertEqual(result["imported"][0], str(inbox / "a.md"))
            self.assertEqual((inbox / "a.md").read_text(encoding="utf-8"), "# A")

    def test_import_all_copies_analysis_pack_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outbox = root / "outbox"
            inbox = root / "inbox"
            pack = outbox / "video-pack"
            pack.mkdir(parents=True)
            (pack / "ask-codex.md").write_text("# Ask", encoding="utf-8")
            (pack / "brief.md").write_text("# Brief", encoding="utf-8")

            result = import_all(outbox=outbox, obsidian_inbox=inbox)

            self.assertEqual(result["count"], 1)
            self.assertEqual(result["imported"][0], str(inbox / "video-pack"))
            # 2026-11-18 規格變更：只匯內容檔，ask-codex.md 不再進 Obsidian
            self.assertEqual((inbox / "video-pack" / "brief.md").read_text(encoding="utf-8"), "# Brief")
            self.assertFalse((inbox / "video-pack" / "ask-codex.md").exists())

    def test_import_all_skips_system_file_pack_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outbox = root / "outbox"
            inbox = root / "inbox"
            bad_pack = outbox / "DS_Store"
            bad_pack.mkdir(parents=True)
            (bad_pack / "ask-codex.md").write_text("# Ignore", encoding="utf-8")

            result = import_all(outbox=outbox, obsidian_inbox=inbox)

            self.assertEqual(result["count"], 0)
            self.assertFalse((inbox / "DS_Store").exists())

    def test_archive_processed_sources_moves_watch_files_to_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "watch"
            watch.mkdir()
            source = watch / "sensitive.pdf"
            source.write_text("private", encoding="utf-8")
            (watch / ".DS_Store").write_bytes(b"system")

            result = archive_processed_sources(watch=watch)

            self.assertEqual(result["count"], 1)
            self.assertFalse(source.exists())
            archived_path = Path(result["archived"][0])
            self.assertEqual(archived_path.parent, watch / "archive")
            self.assertEqual(archived_path.read_text(encoding="utf-8"), "private")
            self.assertTrue((watch / ".DS_Store").exists())

    def test_clean_outbox_moves_pack_folders_to_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outbox = root / "outbox"
            pack = outbox / "old-pack"
            pack.mkdir(parents=True)
            (pack / "ask-codex.md").write_text("# Ask", encoding="utf-8")

            result = clean_outbox(outbox=outbox)

            self.assertEqual(result["count"], 1)
            self.assertFalse(pack.exists())
            archived_path = Path(result["archived"][0])
            self.assertEqual(archived_path.parent, outbox / "archive")
            self.assertEqual((archived_path / "ask-codex.md").read_text(encoding="utf-8"), "# Ask")

    def test_build_video_url_pack_creates_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = build_video_url_pack(url="https://example.com/video", outbox=Path(tmp))

            self.assertIn(result["status"], {"video_pack_ready", "video_pack_needs_ytdlp"})
            self.assertTrue(Path(result["ask_path"]).exists())

    def test_local_ai_status_returns_recommended_model(self):
        result = local_ai_status()

        self.assertIn("recommended_model", result)

    def test_refresh_latest_updates_newest_markdown_in_obsidian_inbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            older = inbox / "older.md"
            latest = inbox / "latest.md"
            older.write_text("# Older\n\n## 轉換內容\n\nolder", encoding="utf-8")
            latest.write_text(
                "---\nsummary_status: pending_manual_refresh\nsummary_model: none\n---\n\n# Latest\n\n## 轉換內容\n\nlatest",
                encoding="utf-8",
            )

            result = refresh_latest(obsidian_inbox=inbox, summarizer=StubSummarizer())

            self.assertEqual(result["path"], str(latest))
            self.assertEqual(result["summary_status"], "rough_local")
            self.assertIn("Local summary.", latest.read_text(encoding="utf-8"))


class ImportOnceTests(unittest.TestCase):
    def test_import_all_skips_items_already_imported(self):
        with tempfile.TemporaryDirectory() as tmp:
            outbox, inbox = Path(tmp) / "outbox", Path(tmp) / "inbox"
            pack = outbox / "Pack 1.8"
            pack.mkdir(parents=True)
            (pack / "ask-codex.md").write_text("ask", encoding="utf-8")
            (outbox / "note.md").write_text("note", encoding="utf-8")

            first = import_all(outbox=outbox, obsidian_inbox=inbox)
            second = import_all(outbox=outbox, obsidian_inbox=inbox)

            self.assertEqual(first["count"], 2)
            self.assertEqual(second["count"], 0)
            self.assertEqual(len(second["skipped"]), 2)
            self.assertEqual(sorted(p.name for p in inbox.iterdir()), ["Pack 1.8", "note.md"])

if __name__ == "__main__":
    unittest.main()
