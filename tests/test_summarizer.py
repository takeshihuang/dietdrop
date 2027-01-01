import unittest

from md_inbox_app.summarizer import choose_preferred_model


class SummarizerTests(unittest.TestCase):
    def test_choose_preferred_model_uses_small_available_model_before_large_models(self):
        models = ["llama3.1:8b", "qwen3.5:4b", "qwen2.5:7b"]

        self.assertEqual(choose_preferred_model(models), "qwen3.5:4b")

    def test_choose_preferred_model_falls_back_to_smallest_size_hint(self):
        models = ["some-model:7b", "tiny-model:1.5b", "mid-model:3b"]

        self.assertEqual(choose_preferred_model(models), "tiny-model:1.5b")


if __name__ == "__main__":
    unittest.main()
