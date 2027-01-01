from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request

from .i18n import language_name, t
from .tools import local_open, progress


MIN_MODEL_SIZE = 4.0  # 更小的模型常漏重點或編內容，不拿來做摘要
LARGE_MODEL_SIZE = 7.0
MAX_SUMMARY_CHUNKS = 12  # 每段約 15 秒，12 段約 3 分鐘；超過的段落會註明沒摘要


def is_local_model(name: str) -> bool:
    """Ollama 的 :cloud 模型會把內容送到雲端，不能當成本機模型用。"""
    return "cloud" not in name.lower().partition(":")[2]


LM_STUDIO = "http://127.0.0.1:1234/v1"
LM_STUDIO_PREFIX = "lmstudio/"


def lmstudio_models() -> list[str]:
    """已經在用 LM Studio 的人不必再裝 Ollama；它的本機伺服器要先打開。"""
    try:
        with local_open(urllib.request.Request(f"{LM_STUDIO}/models"), 1.5) as response:
            items = json.loads(response.read().decode("utf-8")).get("data", [])
    except (OSError, ValueError, AttributeError):
        return []
    names = [str(item.get("id", "")) for item in items if isinstance(item, dict)]
    return [LM_STUDIO_PREFIX + name for name in names if name and "embed" not in name.lower() and is_usable_model(name)]


def is_usable_model(name: str) -> bool:
    return is_local_model(name) and _model_size_score(name) >= MIN_MODEL_SIZE


def choose_preferred_model(models: list[str]) -> str:
    # 優先選 gemma(政治中立、繁中佳、無 thinking),避開 qwen
    models = sorted(filter(is_usable_model, models), key=_model_size_score)
    small = [model for model in models if _model_size_score(model) < LARGE_MODEL_SIZE]
    for pool in (small, models):
        for model in pool:
            if "gemma" in model.lower():
                return model
    for model in small:
        if "qwen" not in model.lower():
            return model
    return models[0] if models else ""


def _model_size_score(model: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)b", model.lower())
    if not match:
        return 999.0
    return float(match.group(1))


class OllamaSummarizer:
    def __init__(
        self,
        host: str = "http://127.0.0.1:11434",
        model: str = "",
        timeout_seconds: float = 120.0,
        max_chars: int = 7000,
    ) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_chars = max_chars

    def summarize(self, text: str) -> tuple[str, str, str]:
        return self._run(self._build_prompt(text[: self.max_chars]))

    def summarize_section(self, text: str) -> tuple[str, str, str]:
        return self._run(self._build_section_prompt(text[: self.max_chars]))

    def _run(self, prompt: str) -> tuple[str, str, str]:
        model = self.model or self._detect_model()
        if not model:
            return "", "pending_summarizer_unavailable", ""
        # 使用者自己選的模型就照用；自動挑到的大模型才跳過，避免電腦變慢
        if not self.model and _model_size_score(model) >= LARGE_MODEL_SIZE:
            return "", "skipped_large_model_not_default", model
        self.model = model

        if model.startswith(LM_STUDIO_PREFIX):
            return self._run_lmstudio(model, prompt)
        # num_ctx 要自己指定：Ollama 預設值放不下 7000 字，會默默砍掉前半段
        payload = json.dumps(
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "keep_alive": "5m",
                "options": {"num_predict": 400, "num_ctx": 8192, "temperature": 0.2},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.host}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with local_open(request, self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError:
            return "", "pending_summarizer_unavailable", model
        except (TimeoutError, socket.timeout, urllib.error.URLError, OSError):
            return "", "skipped_system_busy", model

        summary = str(data.get("response", "")).strip()
        if not summary:
            return "", "pending_empty_summary", model
        return summary, "rough_local", model

    def _run_lmstudio(self, model: str, prompt: str) -> tuple[str, str, str]:
        body = {
            "model": model.removeprefix(LM_STUDIO_PREFIX),
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1200,
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            f"{LM_STUDIO}/chat/completions", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        try:
            with local_open(request, self.timeout_seconds) as response:
                text = json.loads(response.read().decode("utf-8"))["choices"][0]["message"]["content"] or ""
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return "", "pending_summarizer_unavailable", model
        summary = re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.DOTALL).strip()
        return (summary, "rough_local", model) if summary else ("", "pending_empty_summary", model)

    def _detect_model(self) -> str:
        request = urllib.request.Request(f"{self.host}/api/tags", method="GET")
        try:
            with local_open(request, 3.0) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (TimeoutError, socket.timeout, urllib.error.URLError, OSError):
            return next(iter(lmstudio_models()), "")
        names = [item.get("name", "") for item in data.get("models", []) if item.get("name")]
        return choose_preferred_model(names) or next(iter(lmstudio_models()), "")

    def _build_prompt(self, text: str) -> str:
        return t(
            "你是本機知識庫匯入器的粗摘要器。請用繁體中文輸出：\n"
            "1. 三到五點快速摘要\n"
            "2. 關鍵詞\n"
            "3. 值得交給 Claude Code 或 ChatGPT 深讀的段落提示\n\n"
            "只根據下面內容，不要補不存在的事實：\n\n",
            f"Write a rough summary in {language_name()}:\n"
            "1. Three to five key points\n"
            "2. Keywords\n"
            "3. Which passages deserve a closer read\n\n"
            "Use only the text below. Do not add facts:\n\n",
        ) + text

    def _build_section_prompt(self, text: str) -> str:
        return t(
            "請用繁體中文，把下面這一段內容整理成三到五個重點，每點一行，用「- 」開頭。\n"
            "保留重要的名稱和數字。只根據內容，不要補不存在的事實，不要寫開場白。\n\n",
            f"Summarize the text below in {language_name()} as three to five bullet points, one per line, starting with '- '.\n"
            "Keep important names and numbers. Use only the text. No preamble.\n\n",
        ) + text


def summarize_chunks(chunks: list[str], summarizer: OllamaSummarizer | None) -> tuple[str, str]:
    """逐段摘要，回傳 (Markdown, 狀態)。標題對應段落檔名，AI 可以直接跳去讀那一段。"""
    if summarizer is None or not chunks:
        return "", "not_requested"
    parts: list[str] = []
    status = "not_requested"
    model = ""
    total = min(len(chunks), MAX_SUMMARY_CHUNKS)
    for index, chunk in enumerate(chunks[:MAX_SUMMARY_CHUNKS], start=1):
        progress(t(f"本機 AI 摘要第 {index}/{total} 段", f"Summarizing section {index}/{total}"), index / total * 100)
        summary, status, model = summarizer.summarize_section(chunk)
        if status != "rough_local":
            break
        parts.append(f"### chunk-{index:03}\n\n{summary}")
    if not parts:
        return "", status
    note = t(
        f"> 由本機模型 {model} 逐段產生的粗摘要，涵蓋 {len(parts)}/{len(chunks)} 段。用來找段落，引用前請讀原段落確認。",
        f"> Rough section summaries by local model {model}, covering {len(parts)}/{len(chunks)} sections. "
        "Use them to find the right chunk; check the chunk before quoting.",
    )
    return "\n\n".join([note, *parts]), "rough_local"
