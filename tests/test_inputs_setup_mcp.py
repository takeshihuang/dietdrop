import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dietdrop import mcp_server
from dietdrop.analysis_pack import build_analysis_pack, split_chunks
from dietdrop.inputs import expand_inputs, input_kind, process_input
from dietdrop.setup_env import read_pull_stream, recommend_models
from dietdrop.summarizer import OllamaSummarizer, choose_preferred_model, lmstudio_models, summarize_chunks


class FakeSummarizer:
    model = "lmstudio/fake"

    def __init__(self, fail_after: int = 99):
        self.calls = 0
        self.fail_after = fail_after

    def summarize_section(self, text):
        self.calls += 1
        if self.calls > self.fail_after:
            return "", "skipped_system_busy", "gemma3:4b"
        return f"- 重點 {self.calls}", "rough_local", "gemma3:4b"


class InputTests(unittest.TestCase):
    def test_kind_detection(self):
        cases = {
            "https://youtu.be/abc": "youtube",
            "https://www.bilibili.com/video/BV1": "video",
            "https://notyoutube.com/watch": "webpage",
            "/a/b.HEIC": "image",
            "/a/b.mp4": "media",
            "/a/b.pdf": "document",
        }
        for value, kind in cases.items():
            self.assertEqual(input_kind(value), kind, value)

    def test_expand_folder_skips_hidden_and_dependency_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.txt", "sub/b.png", ".git/c.txt", "node_modules/d.txt", ".DS_Store"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x", encoding="utf-8")
            result = expand_inputs([tmp, "https://example.com", "/no/such/file"])
        self.assertEqual([item["name"] for item in result["items"]], ["a.txt", "b.png", "https://example.com"])
        self.assertEqual(result["skipped"], 1)

    def test_process_long_document_writes_section_summary_and_saves_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "report.txt"
            source.write_text("\n\n".join(f"第{i}段內容很長。" * 60 for i in range(80)), encoding="utf-8")
            result = process_input(str(source), Path(tmp) / "outbox", FakeSummarizer())
            brief = (Path(result["pack_dir"]) / "brief.md").read_text(encoding="utf-8")
        self.assertEqual(result["problem"], "")
        self.assertIn("### chunk-001", brief)
        self.assertLess(result["entry_tokens"], result["full_tokens"] / 10)

    def test_unreadable_file_is_reported_not_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "a.pdf"
            source.write_bytes(b"not a pdf")
            with patch("dietdrop.converter.DocumentConverter.convert", return_value=("x", "unsupported_conversion_failed")):
                result = process_input(str(source), Path(tmp) / "outbox")
        self.assertEqual(result["problem"], "document_unreadable")

    def test_english_prompts(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"DIETDROP_LANG": "ja"}):
            source = Path(tmp) / "a.txt"
            source.write_text("hello", encoding="utf-8")
            result = build_analysis_pack(source, Path(tmp) / "outbox")
        self.assertIn("answer in Japanese", result["handoff_text"])

    def test_text_without_blank_lines_is_still_split(self):
        chunks = split_chunks("\n".join(f"| row {i} | value |" for i in range(3000)), 7000)
        self.assertGreater(len(chunks), 5)
        self.assertTrue(all(len(chunk) <= 7100 for chunk in chunks))


class SummaryTests(unittest.TestCase):
    def test_partial_summary_states_coverage(self):
        text, status = summarize_chunks(["a", "b", "c"], FakeSummarizer(fail_after=2))
        self.assertEqual(status, "rough_local")
        self.assertIn("2/3", text)

    def test_cloud_models_are_never_chosen(self):
        self.assertEqual(choose_preferred_model(["glm-5.1:cloud", "gemma4:31b-cloud"]), "")

    def test_auto_detected_large_model_is_skipped(self):
        summarizer = OllamaSummarizer()
        with patch.object(summarizer, "_detect_model", return_value="llama3:70b"):
            self.assertEqual(summarizer.summarize("x")[1], "skipped_large_model_not_default")


class LmStudioTests(unittest.TestCase):
    """用假的 LM Studio 伺服器走一次真的 HTTP。"""

    def test_models_and_summary(self):
        import http.server
        import threading

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, body):
                data = json.dumps(body).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._send({"data": [{"id": "google/gemma-3-4b"}, {"id": "tiny-1b"}, {"id": "text-embedding-nomic"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self._send({"choices": [{"message": {"content": f"<think>hmm</think>- {body['model']}"}}]})

            def log_message(self, *_args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch("dietdrop.summarizer.LM_STUDIO", f"http://127.0.0.1:{server.server_port}/v1"):
            self.assertEqual(lmstudio_models(), ["lmstudio/google/gemma-3-4b"])
            result = OllamaSummarizer(model="lmstudio/google/gemma-3-4b").summarize_section("x")
        self.assertEqual(result, ("- google/gemma-3-4b", "rough_local", "lmstudio/google/gemma-3-4b"))


class SetupTests(unittest.TestCase):
    def test_only_models_this_computer_can_run_are_listed(self):
        expected = {
            4: ("", []),
            8: ("", ["gemma3:4b"]),
            16: ("gemma3:4b", ["gemma3:4b", "gemma3:12b"]),
            24: ("gemma3:12b", ["gemma3:4b", "gemma3:12b"]),
            48: ("gemma3:27b", ["gemma3:4b", "gemma3:12b", "gemma3:27b"]),
        }
        for memory, (recommended, names) in expected.items():
            result = recommend_models(memory, 500)
            self.assertEqual(result["recommended"], recommended, memory)
            self.assertEqual([option["name"] for option in result["options"]], names, memory)

    def test_low_disk_is_flagged(self):
        self.assertFalse(recommend_models(16, 6)["options"][0]["disk_ok"])
        self.assertTrue(recommend_models(16, 9)["options"][0]["disk_ok"])

    def test_pull_errors_and_interruptions_raise(self):
        with self.assertRaises(RuntimeError):
            read_pull_stream([b'{"error":"no such model"}'], "x")
        with self.assertRaises(RuntimeError):
            read_pull_stream([b'{"status":"pulling","total":10,"completed":5}'], "x")
        read_pull_stream([b'{"status":"success"}'], "x")


class McpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.outbox = self.root / "outbox"
        source = self.root / "合約.txt"
        source.write_text("\n\n".join(f"條款{i} " + "內容" * 200 for i in range(60)), encoding="utf-8")
        self.pack = Path(build_analysis_pack(source, self.outbox)["pack_dir"])
        (self.root / "secret.md").write_text("secret", encoding="utf-8")

    def call(self, name, **arguments):
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        result = mcp_server.handle(message, self.outbox)["result"]
        return result["content"][0]["text"], result["isError"]

    def test_latest_overview_lists_chunks_without_full_text(self):
        text, failed = self.call("read_pack")
        self.assertFalse(failed)
        self.assertIn("chunks/chunk-001.md", text)
        self.assertNotIn("條款59", text)

    def test_handoff_carries_content_without_paths_or_reading_instructions(self):
        text = mcp_server.handoff(self.pack)
        self.assertIn("條款0", text)
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("full.md", text)
        short = self.root / "短文.txt"
        short.write_text("三月五日交貨", encoding="utf-8")
        text = mcp_server.handoff(Path(build_analysis_pack(short, self.outbox)["pack_dir"]))
        self.assertIn("三月五日交貨", text)
        self.assertNotIn("source_path", text)

    def test_read_chunk_and_search(self):
        self.assertIn("條款0", self.call("read_pack", file="chunks/chunk-001.md")[0])
        self.assertIn("chunks/", self.call("search_pack", query="條款59")[0])

    def test_cannot_leave_the_pack(self):
        (self.pack / "link.md").symlink_to(self.root / "secret.md")
        (self.outbox / "evil").symlink_to(self.root)
        (self.root / "brief.md").write_text("secret", encoding="utf-8")
        for file in ("../../secret.md", str(self.root / "secret.md"), "link.md"):
            text, failed = self.call("read_pack", file=file)
            self.assertTrue(failed, file)
            self.assertNotEqual(text, "secret")
        self.assertTrue(self.call("read_pack", pack="../")[1])
        self.assertNotIn("evil", self.call("list_packs")[0])

    def test_stdio_session_from_script_path(self):
        script = Path(mcp_server.__file__)
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        result = subprocess.run(
            [sys.executable, "-B", str(script)], input="\n".join(map(json.dumps, lines)) + "\nbroken\n",
            text=True, capture_output=True, cwd="/", check=True,
        )
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(replies[1]["result"]["tools"]), 3)
        self.assertEqual(replies[2]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
