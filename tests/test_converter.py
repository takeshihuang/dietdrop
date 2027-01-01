from pathlib import Path
import sys
import tempfile
import types
import unittest

from md_inbox_app.converter import DocumentConverter


class ConverterTests(unittest.TestCase):
    def test_markitdown_conversion_error_becomes_markdown_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "unsupported.bin"
            source.write_bytes(b"\x00\x01")
            fake_module = types.ModuleType("markitdown")

            class FakeMarkItDown:
                def __init__(self, enable_plugins: bool = False) -> None:
                    self.enable_plugins = enable_plugins

                def convert(self, _source: str):
                    raise RuntimeError("not supported")

            fake_module.MarkItDown = FakeMarkItDown
            original = sys.modules.get("markitdown")
            sys.modules["markitdown"] = fake_module
            try:
                markdown, source_type = DocumentConverter().convert(source)
            finally:
                if original is None:
                    sys.modules.pop("markitdown", None)
                else:
                    sys.modules["markitdown"] = original

            self.assertEqual(source_type, "unsupported_conversion_failed")
            self.assertIn("unsupported.bin", markdown)
            self.assertIn("not supported", markdown)
            self.assertIn("could not be converted", markdown)

    def test_empty_markitdown_result_becomes_scanned_file_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "scan.pdf"
            source.write_bytes(b"%PDF")
            fake_module = types.ModuleType("markitdown")

            class FakeResult:
                text_content = "   "

            class FakeMarkItDown:
                def __init__(self, enable_plugins: bool = False) -> None:
                    self.enable_plugins = enable_plugins

                def convert(self, _source: str):
                    return FakeResult()

            fake_module.MarkItDown = FakeMarkItDown
            original = sys.modules.get("markitdown")
            sys.modules["markitdown"] = fake_module
            try:
                markdown, source_type = DocumentConverter().convert(source)
            finally:
                if original is None:
                    sys.modules.pop("markitdown", None)
                else:
                    sys.modules["markitdown"] = original

            self.assertEqual(source_type, "empty_conversion_no_text_layer")
            self.assertIn("scan.pdf", markdown)
            self.assertIn("no text content", markdown)
            self.assertIn("OCR or vision", markdown)


if __name__ == "__main__":
    unittest.main()
