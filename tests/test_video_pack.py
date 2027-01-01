import io
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from md_inbox_app.video_pack import build_video_pack, resolve_tool, _transcribe_audio


class VideoPackTests(unittest.TestCase):
    def test_resolve_tool_falls_back_to_homebrew_path(self):
        with patch("shutil.which", return_value=None), patch("pathlib.Path.exists", return_value=True):
            self.assertEqual(resolve_tool("yt-dlp"), "/opt/homebrew/bin/yt-dlp")

    def test_build_video_pack_writes_handoff_even_when_ytdlp_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            def missing_runner(*_args, **_kwargs):
                raise FileNotFoundError("yt-dlp")

            result = build_video_pack(
                url="https://example.com/video",
                outbox=Path(tmp),
                runner=missing_runner,
            )

            self.assertEqual(result["status"], "video_pack_needs_ytdlp")
            self.assertTrue(Path(result["ask_path"]).exists())
            self.assertIn("yt-dlp", Path(result["brief_path"]).read_text(encoding="utf-8"))
            self.assertIn("media/", result["handoff_text"])

    def test_build_video_pack_downloads_audio_when_ytdlp_runner_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def fake_runner(args, cwd=None, **_kwargs):
                calls.append(args)
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args,
                        0,
                        stdout='{"title":"繁體中文影片","webpage_url":"https://video.test/watch","duration":123,"uploader":"Channel"}',
                        stderr="",
                    )
                media = Path(cwd) / "media"
                media.mkdir(parents=True, exist_ok=True)
                (media / "audio.m4a").write_bytes(b"audio")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            result = build_video_pack(
                url="https://video.test/watch",
                outbox=Path(tmp),
                transcribe_audio=False,  # 測試時不跑真正的 Whisper
                runner=fake_runner,
            )

            self.assertEqual(result["status"], "video_pack_ready")
            self.assertTrue(Path(result["audio_path"]).exists())
            self.assertIn("audio.m4a", Path(result["ask_path"]).read_text(encoding="utf-8"))
            self.assertTrue(any("-x" in call for call in calls))

    def test_transcribe_audio_writes_transcript_when_whisper_succeeds(self):
        """Whisper 成功時，transcript.md 應該有逐字稿內容。"""
        with tempfile.TemporaryDirectory() as tmp:
            fake_audio = Path(tmp) / "audio.m4a"
            fake_audio.write_bytes(b"fake audio")

            def fake_runner(args, cwd=None, **_kwargs):
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args, 0,
                        stdout='{"title":"測試影片","duration":60,"uploader":"TestCh"}',
                        stderr="",
                    )
                media = Path(cwd) / "media"
                media.mkdir(parents=True, exist_ok=True)
                (media / "audio.m4a").write_bytes(b"audio")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            fake_result = {"text": "這是一段測試逐字稿內容。財務管理很重要。"}

            with patch("md_inbox_app.video_pack._transcribe_audio", return_value=("這是一段測試逐字稿內容。財務管理很重要。", "transcribed")):
                result = build_video_pack(
                    url="https://video.test/transcribe",
                    outbox=Path(tmp),
                    transcribe_audio=True,
                    runner=fake_runner,
                )

            transcript_content = Path(result["transcript_path"]).read_text(encoding="utf-8")
            self.assertEqual(result["transcript_status"], "transcribed")
            self.assertIn("這是一段測試逐字稿內容", transcript_content)
            self.assertIn("逐字稿內容", transcript_content)

    def test_transcribe_audio_suppresses_whisper_console_output(self):
        class FakeWhisperModel:
            def transcribe(self, _audio_path, verbose=False):
                print("Detected language: Chinese")
                return {"text": "安靜寫入逐字稿"}

        fake_whisper = types.SimpleNamespace(load_model=lambda _model: FakeWhisperModel())
        with patch.dict(sys.modules, {"whisper": fake_whisper}):
            captured = io.StringIO()
            with redirect_stdout(captured):
                text, status = _transcribe_audio("/tmp/audio.m4a")

        self.assertEqual(status, "transcribed")
        self.assertEqual(text, "安靜寫入逐字稿")
        self.assertEqual(captured.getvalue(), "")

    def test_transcribed_video_pack_writes_summary_and_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_runner(args, cwd=None, **_kwargs):
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args, 0,
                        stdout='{"title":"長影片","duration":600,"uploader":"TestCh"}',
                        stderr="",
                    )
                media = Path(cwd) / "media"
                media.mkdir(parents=True, exist_ok=True)
                (media / "audio.m4a").write_bytes(b"audio")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            transcript = "第一段重點。" * 900 + "\n\n" + "第二段證據。" * 900
            with patch("md_inbox_app.video_pack._transcribe_audio", return_value=(transcript, "transcribed")):
                result = build_video_pack(
                    url="https://video.test/long",
                    outbox=Path(tmp),
                    transcribe_audio=True,
                    runner=fake_runner,
                )

            summary_path = Path(result["transcript_summary_path"])
            chunk_paths = [Path(path) for path in result["transcript_chunks"]]

            self.assertTrue(summary_path.exists())
            self.assertIn("Transcript Summary", summary_path.read_text(encoding="utf-8"))
            self.assertGreater(len(chunk_paths), 1)
            self.assertTrue(all(path.exists() for path in chunk_paths))
            self.assertIn("transcript-summary.md", Path(result["ask_path"]).read_text(encoding="utf-8"))
            self.assertIn("transcript-chunks", Path(result["outline_path"]).read_text(encoding="utf-8"))

    def test_transcribe_audio_falls_back_gracefully_when_whisper_missing(self):
        """Whisper 未安裝時，transcript.md 應該寫入佔位符而不是崩潰。"""
        with tempfile.TemporaryDirectory() as tmp:
            def fake_runner(args, cwd=None, **_kwargs):
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args, 0,
                        stdout='{"title":"測試影片","duration":60,"uploader":"TestCh"}',
                        stderr="",
                    )
                media = Path(cwd) / "media"
                media.mkdir(parents=True, exist_ok=True)
                (media / "audio.m4a").write_bytes(b"audio")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("md_inbox_app.video_pack._transcribe_audio", return_value=("", "whisper_not_installed")):
                result = build_video_pack(
                    url="https://video.test/no-whisper",
                    outbox=Path(tmp),
                    transcribe_audio=True,
                    runner=fake_runner,
                )

            transcript_content = Path(result["transcript_path"]).read_text(encoding="utf-8")
            self.assertEqual(result["transcript_status"], "whisper_not_installed")
            self.assertIn("No transcript", transcript_content)

    def test_brief_includes_transcript_status(self):
        """brief.md 應該顯示 transcript_status 欄位。"""
        with tempfile.TemporaryDirectory() as tmp:
            def fake_runner(args, cwd=None, **_kwargs):
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args, 0,
                        stdout='{"title":"測試","duration":30,"uploader":"Ch"}',
                        stderr="",
                    )
                media = Path(cwd) / "media"
                media.mkdir(parents=True, exist_ok=True)
                (media / "audio.m4a").write_bytes(b"audio")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("md_inbox_app.video_pack._transcribe_audio", return_value=("逐字稿", "transcribed")):
                result = build_video_pack(
                    url="https://video.test/brief",
                    outbox=Path(tmp),
                    transcribe_audio=True,
                    runner=fake_runner,
                )

            brief_content = Path(result["brief_path"]).read_text(encoding="utf-8")
            self.assertIn("Transcript status", brief_content)
            self.assertIn("transcribed", brief_content)


class VideoPackReuseTests(unittest.TestCase):
    def _runner(self, calls):
        def fake_runner(args, cwd=None, **_kwargs):
            calls.append(args)
            if "--dump-json" in args:
                return subprocess.CompletedProcess(args, 0, stdout='{"title":"Next.js 1.8 教學"}', stderr="")
            media = Path(cwd) / "media"
            media.mkdir(parents=True, exist_ok=True)
            (media / "audio.m4a").write_bytes(b"audio")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        return fake_runner

    def test_title_with_dots_is_not_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = build_video_pack(url="https://video.test/a", outbox=Path(tmp), transcribe_audio=False, runner=self._runner([]))
            self.assertIn("Next.js 1.8 教學-", Path(result["pack_dir"]).name)

    def test_same_url_reuses_transcribed_pack_without_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            with patch("md_inbox_app.video_pack._transcribe_audio", return_value=("逐字稿內容", "transcribed")):
                first = build_video_pack(url="https://video.test/a", outbox=Path(tmp), runner=self._runner(calls))
            calls.clear()
            second = build_video_pack(url="https://video.test/a", outbox=Path(tmp), runner=self._runner(calls))
            self.assertEqual(calls, [])
            self.assertEqual(second["status"], "video_pack_exists")
            self.assertEqual(second["pack_dir"], first["pack_dir"])
            self.assertEqual(len(second["transcript_chunks"]), 1)

    def test_failed_transcript_pack_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = build_video_pack(url="https://video.test/a", outbox=Path(tmp), transcribe_audio=False, runner=self._runner([]))
            second = build_video_pack(url="https://video.test/a", outbox=Path(tmp), transcribe_audio=False, runner=self._runner([]))
            self.assertNotEqual(second["pack_dir"], first["pack_dir"])

class SubtitleTests(unittest.TestCase):
    VTT = """WEBVTT
Kind: captions
Language: zh-TW

00:00:01.000 --> 00:00:03.000 align:start
大家<00:00:01.500><c>好</c>

00:00:03.000 --> 00:00:05.000
大家好
今天講第二件事

01:05.000 --> 01:07.000
一分鐘後的新段落
"""

    def test_parse_vtt_strips_tags_and_rolling_duplicates(self):
        from md_inbox_app.video_pack import parse_vtt
        self.assertEqual(parse_vtt(self.VTT), [(1.0, "大家好"), (3.0, "今天講第二件事"), (65.0, "一分鐘後的新段落")])

    def test_format_timed_lines_adds_timestamps_and_paragraphs(self):
        from md_inbox_app.video_pack import format_timed_lines
        self.assertEqual(
            format_timed_lines([(1.0, "大家好"), (3.0, "第二句"), (65.0, "新段落")]),
            "[00:01] 大家好\n[00:03] 第二句\n\n[01:05] 新段落",
        )

    def test_choose_subtitle_prefers_manual_and_never_machine_translated(self):
        from md_inbox_app.video_pack import choose_subtitle
        vtt = [{"ext": "vtt"}]
        self.assertEqual(choose_subtitle({"subtitles": {"en": vtt, "zh-TW": vtt}}), ("zh-TW", False))
        self.assertEqual(choose_subtitle({"automatic_captions": {"zh-Hant": vtt, "en-orig": vtt}}), ("en-orig", True))
        self.assertIsNone(choose_subtitle({"automatic_captions": {"zh-Hant": vtt}}))

    def test_video_with_subtitles_skips_audio_download_and_uses_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def fake_runner(args, cwd=None, **_kwargs):
                calls.append(args)
                if "--dump-json" in args:
                    return subprocess.CompletedProcess(
                        args, 0, stdout='{"title":"有字幕","subtitles":{"zh-TW":[{"ext":"vtt"}]}}', stderr=""
                    )
                if "--skip-download" in args:
                    (Path(cwd) / "media").mkdir(parents=True, exist_ok=True)
                    (Path(cwd) / "media" / "subs.zh-TW.vtt").write_text(self.VTT, encoding="utf-8")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            result = build_video_pack(url="https://video.test/subs", outbox=Path(tmp), runner=fake_runner)

            self.assertEqual(result["transcript_status"], "subtitles")
            self.assertEqual(result["audio_status"], "skipped_has_subtitles")
            self.assertFalse(any("-x" in call for call in calls))
            self.assertIn("[00:01] 大家好", Path(result["transcript_path"]).read_text(encoding="utf-8"))
            ask = Path(result["ask_path"]).read_text(encoding="utf-8")
            self.assertIn("`brief.md`", ask)
            self.assertNotIn(tmp, ask)
            self.assertIn(tmp, result["handoff_text"])


if __name__ == "__main__":
    unittest.main()
