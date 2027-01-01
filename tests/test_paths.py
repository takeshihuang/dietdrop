from pathlib import Path
import tempfile
import unittest

from md_inbox_app.paths import is_user_source_file, safe_markdown_name, unique_output_path


class PathTests(unittest.TestCase):
    def test_safe_markdown_name_removes_unsafe_characters(self):
        self.assertEqual(safe_markdown_name("  My: PDF/File?.pdf  "), "My PDF File.md")

    def test_unique_output_path_adds_counter_when_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            existing = tmp_path / "report.md"
            existing.write_text("old", encoding="utf-8")

            self.assertEqual(unique_output_path(tmp_path, "report.md"), tmp_path / "report-2.md")

    def test_is_user_source_file_ignores_hidden_system_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source.pdf"
            hidden = tmp_path / ".DS_Store"
            source.write_text("source", encoding="utf-8")
            hidden.write_text("hidden", encoding="utf-8")

            self.assertTrue(is_user_source_file(source))
            self.assertFalse(is_user_source_file(hidden))


class UniqueDirPathTests(unittest.TestCase):
    def test_keeps_dots_in_folder_name(self):
        from md_inbox_app.paths import unique_dir_path
        with tempfile.TemporaryDirectory() as tmp:
            name = "Vercel 开源 1.8 万 star-abcd1234"
            self.assertEqual(unique_dir_path(Path(tmp), name).name, name)
            (Path(tmp) / name).mkdir()
            self.assertEqual(unique_dir_path(Path(tmp), name).name, f"{name}-2")

if __name__ == "__main__":
    unittest.main()
