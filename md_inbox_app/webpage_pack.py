from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .analysis_pack import compact_preview, split_chunks
from .i18n import is_zh_hant, language_name
from .paths import atomic_write_text, safe_markdown_name, unique_dir_path
from .summarizer import OllamaSummarizer, summarize_chunks


USER_AGENT = "MarkdownInbox/1.1 (+https://github.com/takeshihuang/markdown-inbox)"


def build_webpage_pack(
    url: str,
    outbox: Path,
    summarizer: OllamaSummarizer | None = None,
) -> dict[str, Any]:
    """抓取一般網頁內容，轉成 Markdown 分析包存入 outbox。"""
    url = url.strip()
    if not url:
        raise ValueError("URL is required")

    content, fetch_status, title = _fetch_webpage(url)

    pack_name = safe_markdown_name(f"{title}-{_url_digest(url)}.md").removesuffix(".md")
    pack_dir = unique_dir_path(outbox, pack_name)
    pack_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc).isoformat()

    full_path = pack_dir / "full.md"
    brief_path = pack_dir / "brief.md"
    ask_path = pack_dir / "ask-codex.md"

    chunks = split_chunks(content) if content else []
    chunk_names: list[str] = []
    if len(chunks) > 1:  # 短文直接讀 full.md，不用切
        for index, chunk in enumerate(chunks, start=1):
            chunk_names.append(f"chunks/chunk-{index:03}.md")
            atomic_write_text(pack_dir / chunk_names[-1], f"# Chunk {index:03} / {len(chunks):03}: {title}\n\n{chunk}\n")
    summary, summary_status = summarize_chunks(chunks if chunk_names else [], summarizer)

    atomic_write_text(full_path, _render_full(url, title, content, fetch_status, now))
    atomic_write_text(brief_path, _render_brief(url, title, fetch_status, now, chunk_names, summary, content))
    atomic_write_text(ask_path, _render_ask(url, Path(os.path.relpath(brief_path, pack_dir)), Path(os.path.relpath(full_path, pack_dir)), chunk_names))

    handoff_text = _render_handoff(ask_path, brief_path, full_path)
    return {
        "source": url,
        "title": title,
        "pack_dir": str(pack_dir),
        "full_path": str(full_path),
        "brief_path": str(brief_path),
        "ask_path": str(ask_path),
        "fetch_status": fetch_status,
        "chunks": [str(pack_dir / name) for name in chunk_names],
        "summary_status": summary_status,
        "handoff_text": handoff_text,
        "status": "webpage_pack_ready" if fetch_status == "fetched" else "webpage_pack_partial",
    }


def _fetch_webpage(url: str) -> tuple[str, str, str]:
    """用 MarkItDown 抓網頁，回傳 (內容, 狀態, 標題)。"""
    try:
        from markitdown import MarkItDown  # type: ignore
    except ImportError:
        return "", "markitdown_not_installed", _title_from_url(url)

    try:
        import requests

        # 沒有表明身分的請求，維基百科等網站會直接回 403
        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        result = MarkItDown(enable_plugins=False, requests_session=session).convert(url)
        text = str(getattr(result, "text_content", "") or "").strip()
        title = str(getattr(result, "title", "") or "").strip() or _title_from_url(url)
        if not text:
            return "", "fetch_empty", title
        return text, "fetched", title
    except Exception as exc:
        return "", f"fetch_failed: {exc}", _title_from_url(url)


def _title_from_url(url: str) -> str:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    return parts[-1].replace("-", " ").replace("_", " ") if parts else parsed.netloc or "webpage"


def _url_digest(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:8]


def _render_full(url: str, title: str, content: str, status: str, now: str) -> str:
    lines = [
        "---",
        f'source_url: "{url}"',
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"fetch_status: {status}",
        f"fetched_at: {now}",
        "pack_role: full",
        "---",
        "",
        f"# {title}",
        "",
    ]
    if content:
        lines += ["## 網頁內容", "", content, ""]
    else:
        lines += [f"> 無法取得內容，狀態：{status}", ""]
    return "\n".join(lines)


def _render_brief(url: str, title: str, status: str, now: str, chunk_names: list[str], summary: str, content: str) -> str:
    lines = [
        f"# Brief: {title}",
        "",
        "## Source",
        "",
        f"- URL: `{url}`",
        f"- Fetch status: `{status}`",
        f"- Fetched at: {now}",
        "",
        "## How to use this pack",
        "",
    ]
    if chunk_names:
        lines += ["Open only the chunks that match the question. Use `full.md` only when they are not enough.", ""]
        lines += [f"- `{name}`" for name in chunk_names]
    else:
        lines.append("Short page: read `full.md` directly.")
    if summary:
        lines += ["", "## Section Summary", "", summary]
    elif chunk_names:
        lines += ["", "## Opening Excerpt (not a summary)", "", compact_preview(content)]
    return "\n".join(lines) + "\n"


def _render_ask(url: str, brief_path: Path, full_path: Path, chunk_names: list[str]) -> str:
    if not is_zh_hant():
        return "\n".join([
            "# Ask AI: Webpage Pack",
            "",
            f"Analyze this webpage pack and answer in {language_name()}.",
            "",
            "(Paths are relative to the folder that holds this file.)",
            "",
            f"- Read first: `{brief_path}`",
            f"- Full text{' (only if the chunks are not enough)' if chunk_names else ''}: `{full_path}`",
            "",
            f"Original URL: {url}",
            "",
        ])
    return "\n".join([
        "# Ask Codex / Claude Code: Webpage Pack",
        "",
        "請用繁體中文分析這份網頁資料包。",
        "",
        "（以下路徑都相對於這個檔案所在的資料夾）",
        "",
        "請先讀：",
        f"- `{brief_path}`",
        "",
        "需要細節時只讀 chunks/ 裡相關的段落，不夠再讀全文：" if chunk_names else "內容不長，直接讀全文：",
        f"- `{full_path}`",
        "",
        f"原始網址：{url}",
        "",
    ])


def _render_handoff(ask_path: Path, brief_path: Path, full_path: Path) -> str:
    if not is_zh_hant():
        return "\n".join([
            f"Analyze this local webpage pack and answer in {language_name()}.",
            "",
            f"Start here: {ask_path}",
            f"Read first: {brief_path}",
            f"Full text: {full_path}",
        ])
    return "\n".join([
        "請用繁體中文分析這份本機 Webpage Pack。",
        "",
        f"入口提示：{ask_path}",
        f"先讀：{brief_path}",
        f"完整內容：{full_path}",
    ])
