from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from md_inbox_app.url_router import classify_url, is_youtube_url
from md_inbox_app.cli import process_url


class UrlRouterTests(unittest.TestCase):

    def test_youtube_com_is_youtube(self):
        self.assertTrue(is_youtube_url("https://www.youtube.com/watch?v=abc123"))

    def test_youtu_be_is_youtube(self):
        self.assertTrue(is_youtube_url("https://youtu.be/abc123"))

    def test_m_youtube_is_youtube(self):
        self.assertTrue(is_youtube_url("https://m.youtube.com/watch?v=abc123"))

    def test_music_youtube_is_youtube(self):
        self.assertTrue(is_youtube_url("https://music.youtube.com/watch?v=abc123"))

    def test_general_url_is_not_youtube(self):
        self.assertFalse(is_youtube_url("https://example.com/article"))

    def test_medium_is_not_youtube(self):
        self.assertFalse(is_youtube_url("https://medium.com/@author/some-post"))

    def test_classify_youtube(self):
        self.assertEqual(classify_url("https://www.youtube.com/watch?v=abc"), "youtube")

    def test_classify_webpage(self):
        self.assertEqual(classify_url("https://news.ycombinator.com/item?id=123"), "webpage")

    def test_classify_strips_whitespace(self):
        self.assertEqual(classify_url("  https://youtu.be/abc  "), "youtube")


class ProcessUrlTests(unittest.TestCase):

    def test_process_url_routes_youtube_to_video_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("md_inbox_app.cli.build_video_pack") as mock_video:
                mock_video.return_value = {
                    "status": "video_pack_ready",
                    "audio_status": "downloaded",
                    "transcript_status": "transcribed",
                    "pack_dir": tmp,
                    "source": "https://youtu.be/abc",
                }
                result = process_url("https://youtu.be/abc", Path(tmp))
                mock_video.assert_called_once()
                self.assertEqual(result["url_type"], "youtube")

    def test_process_url_routes_webpage_to_webpage_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("md_inbox_app.cli.build_webpage_pack") as mock_web:
                mock_web.return_value = {
                    "status": "webpage_pack_ready",
                    "fetch_status": "fetched",
                    "pack_dir": tmp,
                    "title": "Test Article",
                    "source": "https://example.com/article",
                }
                result = process_url("https://example.com/article", Path(tmp))
                mock_web.assert_called_once()
                self.assertEqual(result["url_type"], "webpage")

    def test_process_url_youtube_passes_transcribe_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("md_inbox_app.cli.build_video_pack") as mock_video:
                mock_video.return_value = {"status": "ok", "pack_dir": tmp}
                process_url("https://www.youtube.com/watch?v=xyz", Path(tmp))
                call_kwargs = mock_video.call_args
                self.assertTrue(call_kwargs.kwargs.get("transcribe_audio", False))


class WebpagePackTests(unittest.TestCase):

    def test_webpage_pack_with_markitdown_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_result = type("R", (), {"text_content": "這是文章內容", "title": "測試文章"})()
            with patch("markitdown.MarkItDown") as mock_md:
                mock_md.return_value.convert.return_value = fake_result
                from md_inbox_app.webpage_pack import build_webpage_pack
                result = build_webpage_pack("https://example.com/test", Path(tmp))

            self.assertEqual(result["fetch_status"], "fetched")
            self.assertEqual(result["title"], "測試文章")
            self.assertIn("測試文章", Path(result["full_path"]).read_text(encoding="utf-8"))

    def test_long_page_without_local_model_still_has_an_excerpt(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = ("\n\n".join(f"第{i}段" + "內容" * 300 for i in range(40)), "fetched", "長文")
            with patch("md_inbox_app.webpage_pack._fetch_webpage", return_value=page):
                from md_inbox_app.webpage_pack import build_webpage_pack
                result = build_webpage_pack("https://example.com/long", Path(tmp))
            brief = Path(result["brief_path"]).read_text(encoding="utf-8")
            self.assertGreater(len(result["chunks"]), 1)
            self.assertIn("第0段", brief)

    def test_webpage_pack_fetch_failure_still_creates_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("markitdown.MarkItDown") as mock_md:
                mock_md.return_value.convert.side_effect = Exception("連線失敗")
                from md_inbox_app.webpage_pack import build_webpage_pack
                result = build_webpage_pack("https://example.com/fail", Path(tmp))

            self.assertIn("fetch_failed", result["fetch_status"])
            self.assertTrue(Path(result["brief_path"]).exists())
            self.assertTrue(Path(result["ask_path"]).exists())


if __name__ == "__main__":
    unittest.main()
