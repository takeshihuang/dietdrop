from pathlib import Path
import tempfile
import unittest

from md_inbox_app.summary_refresh import refresh_summary, status_label


class FakeSummarizer:
    def summarize(self, text: str):
        self.received = text
        return "補上的本機摘要", "rough_local", "qwen3.5:4b"


class SummaryRefreshTests(unittest.TestCase):
    def test_status_label_explains_skipped_system_busy(self):
        self.assertEqual(status_label("skipped_system_busy"), "摘要跳過：系統忙或 Ollama 回應逾時")

    def test_refresh_summary_updates_frontmatter_and_inserts_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "note.md"
            path.write_text(
                "\n".join(
                    [
                        "---",
                        "summary_status: skipped_system_busy",
                        "summary_model: qwen3.5:4b",
                        "---",
                        "",
                        "# Note",
                        "",
                        "## 轉換內容",
                        "",
                        "正文內容",
                    ]
                ),
                encoding="utf-8",
            )
            summarizer = FakeSummarizer()

            status, model = refresh_summary(path, summarizer)

            written = path.read_text(encoding="utf-8")
            self.assertEqual(status, "rough_local")
            self.assertEqual(model, "qwen3.5:4b")
            self.assertEqual(summarizer.received, "正文內容")
            self.assertIn("summary_status: rough_local", written)
            self.assertIn("## 快速摘要\n\n補上的本機摘要\n\n## 轉換內容", written)


if __name__ == "__main__":
    unittest.main()
