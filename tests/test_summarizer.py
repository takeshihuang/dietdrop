import unittest

from dietdrop.summarizer import choose_preferred_model


class SummarizerTests(unittest.TestCase):
    def test_choose_preferred_model_uses_small_available_model_before_large_models(self):
        models = ["llama3.1:8b", "qwen3.5:4b", "qwen2.5:7b"]

        self.assertEqual(choose_preferred_model(models), "qwen3.5:4b")

    def test_models_too_small_for_useful_summaries_are_ignored(self):
        self.assertEqual(choose_preferred_model(["gemma3:1b", "tiny-model:1.5b", "mid-model:3b"]), "")
        self.assertEqual(choose_preferred_model(["gemma3:1b", "gemma3:4b"]), "gemma3:4b")


if __name__ == "__main__":
    unittest.main()
