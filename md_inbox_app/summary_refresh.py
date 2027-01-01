from __future__ import annotations

import re
from pathlib import Path

from .paths import atomic_write_text
from .summarizer import OllamaSummarizer


STATUS_LABELS = {
    "rough_local": "摘要完成：本機粗摘要",
    "pending_manual_refresh": "摘要待補：請按 Refresh summaries 手動補摘要",
    "pending_summarizer_unavailable": "摘要待補：Ollama 目前不可用",
    "skipped_system_busy": "摘要跳過：系統忙或 Ollama 回應逾時",
    "skipped_large_model_not_default": "摘要跳過：目前模型偏大，為了順暢未自動執行",
    "pending_empty_summary": "摘要待補：模型沒有回傳內容",
}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, f"摘要狀態：{status}")


def refresh_summary(path: Path, summarizer: OllamaSummarizer | None = None) -> tuple[str, str]:
    summarizer = summarizer or OllamaSummarizer()
    content = path.read_text(encoding="utf-8")
    converted = extract_converted_content(content)
    summary, status, model = summarizer.summarize(converted)
    updated = update_summary(content, summary=summary, status=status, model=model)
    atomic_write_text(path, updated)
    return status, model


def extract_converted_content(content: str) -> str:
    marker = "\n## 轉換內容\n"
    if marker not in content:
        return content.strip()
    return content.split(marker, 1)[1].strip()


def update_summary(content: str, summary: str, status: str, model: str) -> str:
    updated = _replace_frontmatter_field(content, "summary_status", status)
    updated = _replace_frontmatter_field(updated, "summary_model", model or "none")
    body = _remove_existing_summary(updated)
    if not summary:
        return body

    marker = "\n## 轉換內容\n"
    if marker not in body:
        return body.rstrip() + "\n\n## 快速摘要\n\n" + summary.strip() + "\n"

    before, after = body.split(marker, 1)
    return before.rstrip() + "\n\n## 快速摘要\n\n" + summary.strip() + "\n" + marker + after


def _replace_frontmatter_field(content: str, key: str, value: str) -> str:
    pattern = re.compile(rf"^{re.escape(key)}: .*$", re.MULTILINE)
    replacement = f"{key}: {value}"
    if pattern.search(content):
        return pattern.sub(replacement, content, count=1)
    if content.startswith("---\n"):
        return content.replace("---\n", f"---\n{replacement}\n", 1)
    return f"---\n{replacement}\n---\n\n{content}"


def _remove_existing_summary(content: str) -> str:
    pattern = re.compile(r"\n## 快速摘要\n.*?(?=\n## 轉換內容\n|\Z)", re.DOTALL)
    return pattern.sub("", content, count=1)
