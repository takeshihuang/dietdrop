from pathlib import Path
import tempfile
import unittest

from md_inbox_app.analysis_pack import build_analysis_pack


class AnalysisPackTests(unittest.TestCase):
    def test_build_analysis_pack_writes_token_saving_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.txt"
            source.write_text("# Title\n\n" + ("A useful paragraph.\n\n" * 120), encoding="utf-8")

            result = build_analysis_pack(source=source, outbox=root / "outbox", chunk_chars=600)

            self.assertEqual(result["source"], str(source))
            self.assertTrue(Path(result["pack_dir"]).is_dir())
            self.assertTrue(Path(result["full_path"]).exists())
            self.assertTrue(Path(result["brief_path"]).exists())
            self.assertTrue(Path(result["outline_path"]).exists())
            self.assertTrue(Path(result["ask_path"]).exists())
            self.assertTrue(Path(result["source_copy_path"]).exists())
            self.assertGreaterEqual(len(result["chunks"]), 2)
            self.assertIn("ask-codex.md", result["handoff_text"])
            self.assertIn("brief.md", result["handoff_text"])
            self.assertIn("source/source.txt", result["handoff_text"])
            self.assertIn("不要先讀 full.md", result["handoff_text"])
            self.assertIn("full.md", Path(result["full_path"]).name)
            self.assertIn("brief.md", Path(result["brief_path"]).name)

            ask = Path(result["ask_path"]).read_text(encoding="utf-8")
            self.assertIn("brief.md", ask)
            self.assertIn("outline.md", ask)
            self.assertIn("source/source.txt", ask)
            self.assertIn("不要先讀 full.md", ask)

    def test_outline_includes_headings_and_chunk_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "meeting.txt"
            source.write_text("# Main\n\n## Decision\n\nDetails", encoding="utf-8")

            result = build_analysis_pack(source=source, outbox=root / "outbox", chunk_chars=80)

            outline = Path(result["outline_path"]).read_text(encoding="utf-8")
            self.assertIn("# Analysis Outline", outline)
            self.assertIn("# Main", outline)
            self.assertIn("## Decision", outline)
            self.assertIn("chunks/chunk-001.md", outline)


if __name__ == "__main__":
    unittest.main()
