from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Callable

from .summarizer import OllamaSummarizer, choose_preferred_model, is_usable_model


Runner = Callable[..., subprocess.CompletedProcess]
RECOMMENDED_MODEL = "gemma3:4b"


def _ollama_bin() -> str:
    """找出 ollama 執行檔的完整路徑。

    從 Finder/Dock 啟動 App 時,系統 PATH 很精簡(常只有 /usr/bin:/bin),
    找不到裝在 /usr/local/bin 或 /opt/homebrew/bin 的 ollama,
    會誤判成「未安裝」。這裡補上常見安裝位置。
    """
    found = shutil.which("ollama")
    if found:
        return found
    for candidate in (
        "/usr/local/bin/ollama",
        "/opt/homebrew/bin/ollama",
        os.path.expanduser("~/.ollama/bin/ollama"),
        "/Applications/Ollama.app/Contents/Resources/ollama",
        os.path.expanduser("~/Applications/Ollama.app/Contents/Resources/ollama"),
    ):
        if os.path.exists(candidate):
            return candidate
    return "ollama"  # 最後退而求其次,讓 subprocess 自己找(可能 FileNotFoundError)


def inspect_local_ai(runner: Runner = subprocess.run) -> dict[str, Any]:
    try:
        result = runner([_ollama_bin(), "list"], text=True, capture_output=True, check=False)
    except FileNotFoundError:
        return {
            "status": "ollama_not_installed",
            "ollama_installed": False,
            "models": [],
            "selected_model": "",
            "recommended_model": RECOMMENDED_MODEL,
            "message": "尚未安裝 Ollama。沒有本機 AI 也能正常建立分析包。",
        }

    if result.returncode != 0:
        return {
            "status": "ollama_unavailable",
            "ollama_installed": True,
            "models": [],
            "selected_model": "",
            "recommended_model": RECOMMENDED_MODEL,
            "message": (result.stderr or result.stdout or "Ollama 沒有回應。").strip(),
        }

    models = _parse_ollama_list(result.stdout)
    selected = choose_preferred_model(models)
    status = "ready" if selected else "no_models"
    message = (
        f"使用 {selected} 產生本機粗摘要。"
        if selected
        else f"尚未安裝本機模型，建議安裝：{RECOMMENDED_MODEL}。"
    )
    return {
        "status": status,
        "ollama_installed": True,
        "models": models,
        "selected_model": selected,
        "recommended_model": RECOMMENDED_MODEL,
        "message": message,
    }


def test_summary(
    model: str,
    summarizer_factory: Callable[[str], OllamaSummarizer] | None = None,
) -> dict[str, Any]:
    model = model.strip() or RECOMMENDED_MODEL
    factory = summarizer_factory or (lambda selected: OllamaSummarizer(model=selected, timeout_seconds=120.0))
    summarizer = factory(model)
    summary, status, used_model = summarizer.summarize(
        "這是一段本機模型測試文字。請確認你可以用繁體中文產生簡短摘要。"
    )
    return {
        "status": status,
        "model": used_model or model,
        "summary": summary,
    }


def _parse_ollama_list(output: str) -> list[str]:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    models: list[str] = []
    for line in lines[1:]:
        parts = line.split()
        if parts and is_usable_model(parts[0]):
            models.append(parts[0])
    return models
