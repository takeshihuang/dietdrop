import subprocess
import unittest

from md_inbox_app.local_ai import RECOMMENDED_MODEL, inspect_local_ai
from md_inbox_app.local_ai import test_summary as run_summary_test


class LocalAiTests(unittest.TestCase):
    def test_inspect_local_ai_reports_missing_ollama(self):
        def missing_runner(*_args, **_kwargs):
            raise FileNotFoundError("ollama")

        result = inspect_local_ai(runner=missing_runner)

        self.assertEqual(result["status"], "ollama_not_installed")
        self.assertFalse(result["ollama_installed"])
        self.assertEqual(result["recommended_model"], RECOMMENDED_MODEL)

    def test_inspect_local_ai_lists_models_and_selects_small_model(self):
        def fake_runner(args, **_kwargs):
            self.assertTrue(args[0].endswith("ollama"))
            self.assertEqual(args[1], "list")
            return subprocess.CompletedProcess(
                args,
                0,
                stdout="NAME              ID      SIZE\nllama3.1:8b       a       4.9 GB\nqwen3.5:4b        b       2.6 GB\n",
                stderr="",
            )

        result = inspect_local_ai(runner=fake_runner)

        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["selected_model"], "qwen3.5:4b")
        self.assertEqual(result["models"], ["llama3.1:8b", "qwen3.5:4b"])

    def test_summary_test_uses_selected_model(self):
        class FakeSummarizer:
            def __init__(self, model: str):
                self.model = model

            def summarize(self, text: str):
                return f"{self.model}: {text[:4]}", "rough_local", self.model

        result = run_summary_test("qwen3.5:4b", summarizer_factory=FakeSummarizer)

        self.assertEqual(result["status"], "rough_local")
        self.assertEqual(result["model"], "qwen3.5:4b")
        self.assertIn("qwen3.5:4b", result["summary"])


if __name__ == "__main__":
    unittest.main()
