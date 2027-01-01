from pathlib import Path
import tempfile
import unittest

from md_inbox_app.pipeline import ConversionPipeline, PipelineConfig, import_pack_to_obsidian, import_to_obsidian


class FakeConverter:
    def convert(self, source: Path):
        return "# Converted\n\nImportant content.", "text"


class FakeSummarizer:
    def summarize(self, text: str):
        return "Short local summary.", "rough_local", "qwen3.5:4b"


class BusySummarizer:
    def summarize(self, text: str):
        return "", "skipped_system_busy", ""


class ExplodingSummarizer:
    def summarize(self, text: str):
        raise AssertionError("conversion should not call a summarizer by default")


class PipelineTests(unittest.TestCase):
    def test_pipeline_writes_markdown_to_outbox_without_auto_importing_to_obsidian(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "Source File.txt"
            source.write_text("raw", encoding="utf-8")
            outbox = tmp_path / "outbox"
            inbox = tmp_path / "obsidian-inbox"

            pipeline = ConversionPipeline(
                PipelineConfig(outbox=outbox, obsidian_inbox=inbox, summarize_on_convert=True),
                converter=FakeConverter(),
                summarizer=FakeSummarizer(),
            )

            result = pipeline.process(source)

            self.assertEqual(result.status, "converted")
            written = result.output_path.read_text(encoding="utf-8")
            self.assertIn("summary_status: rough_local", written)
            self.assertIn("summary_model: qwen3.5:4b", written)
            self.assertIn("## 快速摘要", written)
            self.assertIn("Short local summary.", written)
            self.assertIn("## 轉換內容", written)
            self.assertEqual(result.obsidian_path, None)
            self.assertFalse((inbox / result.output_path.name).exists())
            self.assertFalse(list(inbox.glob("*.tmp")))

    def test_pipeline_does_not_run_summary_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "Photo.jpg"
            source.write_text("raw", encoding="utf-8")

            pipeline = ConversionPipeline(
                PipelineConfig(outbox=tmp_path / "outbox", obsidian_inbox=tmp_path / "inbox"),
                converter=FakeConverter(),
                summarizer=ExplodingSummarizer(),
            )

            result = pipeline.process(source)

            written = result.output_path.read_text(encoding="utf-8")
            self.assertEqual(result.summary_status, "pending_manual_refresh")
            self.assertIn("summary_status: pending_manual_refresh", written)
            self.assertIn("summary_model: none", written)
            self.assertNotIn("## 快速摘要", written)

    def test_import_to_obsidian_copies_existing_markdown_manually(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            outbox_file = tmp_path / "outbox" / "note.md"
            outbox_file.parent.mkdir()
            outbox_file.write_text("# Note", encoding="utf-8")
            inbox = tmp_path / "obsidian-inbox"

            imported = import_to_obsidian(outbox_file, inbox)

            self.assertEqual(imported, inbox / "note.md")
            self.assertEqual(imported.read_text(encoding="utf-8"), "# Note")
            self.assertFalse(list(inbox.glob("*.tmp")))

    def test_import_pack_to_obsidian_copies_markdown_pack_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pack = tmp_path / "outbox" / "video-pack"
            (pack / "media").mkdir(parents=True)
            (pack / "ask-codex.md").write_text("# Ask", encoding="utf-8")
            (pack / "brief.md").write_text("# Brief", encoding="utf-8")
            (pack / "media" / "audio.m4a").write_bytes(b"audio")
            inbox = tmp_path / "obsidian-inbox"

            imported = import_pack_to_obsidian(pack, inbox)

            self.assertEqual(imported, inbox / "video-pack")
            # 2026-11-18 規格變更：只匯內容檔，ask-codex.md 不再進 Obsidian
            self.assertEqual((imported / "brief.md").read_text(encoding="utf-8"), "# Brief")
            self.assertFalse((imported / "ask-codex.md").exists())
            self.assertFalse((imported / "media" / "audio.m4a").exists())

    def test_pipeline_keeps_markdown_when_local_summary_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "Long Video.mp4"
            source.write_text("raw", encoding="utf-8")

            pipeline = ConversionPipeline(
                PipelineConfig(
                    outbox=tmp_path / "outbox",
                    obsidian_inbox=tmp_path / "inbox",
                    summarize_on_convert=True,
                ),
                converter=FakeConverter(),
                summarizer=BusySummarizer(),
            )

            result = pipeline.process(source)

            written = result.output_path.read_text(encoding="utf-8")
            self.assertEqual(result.status, "converted")
            self.assertIn("summary_status: skipped_system_busy", written)
            self.assertNotIn("## 快速摘要", written)
            self.assertIn("Important content.", written)


if __name__ == "__main__":
    unittest.main()
