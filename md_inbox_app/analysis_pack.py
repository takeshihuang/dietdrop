from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .converter import DocumentConverter
from .i18n import is_zh_hant, language_name
from .paths import atomic_write_text, safe_markdown_name, unique_dir_path
from .summarizer import OllamaSummarizer, summarize_chunks


DEFAULT_CHUNK_CHARS = 7000


def build_analysis_pack(
    source: Path,
    outbox: Path,
    chunk_chars: int = DEFAULT_CHUNK_CHARS,
    converter: DocumentConverter | None = None,
    summarizer: OllamaSummarizer | None = None,
) -> dict[str, Any]:
    converter = converter or DocumentConverter()
    markdown, source_type = converter.convert(source)
    pack_dir = _unique_pack_dir(outbox, safe_markdown_name(source.name).removesuffix(".md"))
    chunks_dir = pack_dir / "chunks"
    source_dir = pack_dir / "source"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    full_path = pack_dir / "full.md"
    brief_path = pack_dir / "brief.md"
    outline_path = pack_dir / "outline.md"
    ask_path = pack_dir / "ask-codex.md"
    source_copy_path = source_dir / source.name
    shutil.copy2(source, source_copy_path)

    def rel(path: Path) -> Path:
        # 包內檔案互相引用用相對路徑，搬去 archive 或 Obsidian 也不會失效
        return Path(os.path.relpath(path, pack_dir))

    chunks = split_chunks(markdown, chunk_chars)
    chunk_paths: list[Path] = []
    for index, chunk in enumerate(chunks, start=1):
        chunk_path = chunks_dir / f"chunk-{index:03}.md"
        atomic_write_text(chunk_path, _render_chunk(source, index, len(chunks), chunk))
        chunk_paths.append(chunk_path)

    readable = not source_type.startswith(("unsupported", "empty", "image_not_read"))
    # 只有一小段的文件直接讀就好，不用再摘要
    summary, summary_status = summarize_chunks(chunks if readable and len(chunks) > 1 else [], summarizer)

    atomic_write_text(full_path, _render_full(source, source_type, markdown))
    atomic_write_text(
        brief_path,
        _render_brief(source, source_type, markdown, rel(full_path), rel(outline_path), chunk_paths, rel(source_copy_path), summary),
    )
    atomic_write_text(outline_path, _render_outline(source, source_type, markdown, chunk_paths))
    handoff_text = _render_handoff_text(source, ask_path, brief_path, outline_path, source_copy_path)
    atomic_write_text(
        ask_path,
        _render_ask_prompt(source, rel(brief_path), rel(outline_path), [rel(p) for p in chunk_paths], rel(full_path), rel(source_copy_path)),
    )

    return {
        "source": str(source),
        "pack_dir": str(pack_dir),
        "full_path": str(full_path),
        "brief_path": str(brief_path),
        "outline_path": str(outline_path),
        "ask_path": str(ask_path),
        "source_copy_path": str(source_copy_path),
        "chunks": [str(path) for path in chunk_paths],
        "handoff_text": handoff_text,
        "source_type": source_type,
        "readable": readable,
        "summary_status": summary_status,
        "status": "analysis_pack_ready",
    }


def _unique_pack_dir(outbox: Path, base_name: str) -> Path:
    return unique_dir_path(outbox, base_name)


def split_chunks(markdown: str, chunk_chars: int = DEFAULT_CHUNK_CHARS) -> list[str]:
    text = markdown.strip()
    if not text:
        return ["No converted content was produced."]

    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    limit = max(400, chunk_chars)

    for paragraph in _break_long(paragraphs, limit):
        paragraph_len = len(paragraph) + 2
        if current and current_len + paragraph_len > limit:
            chunks.append("\n\n".join(current).strip())
            current = []
            current_len = 0
        current.append(paragraph)
        current_len += paragraph_len

    if current:
        chunks.append("\n\n".join(current).strip())
    return chunks


def _break_long(paragraphs: list[str], limit: int) -> list[str]:
    """沒有空行的長內容（大表格、單行文字）改用換行切，再不行才硬切，避免一段就是整份文件。"""
    pieces: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= limit:
            pieces.append(paragraph)
            continue
        current = ""
        for line in paragraph.splitlines(keepends=True):
            while len(line) > limit:
                if current:
                    pieces.append(current.rstrip("\n"))
                    current = ""
                pieces.append(line[:limit])
                line = line[limit:]
            if current and len(current) + len(line) > limit:
                pieces.append(current.rstrip("\n"))
                current = ""
            current += line
        if current.strip():
            pieces.append(current.rstrip("\n"))
    return pieces


def _render_full(source: Path, source_type: str, markdown: str) -> str:
    return "\n".join(
        [
            "---",
            f'source_file: "{source.name}"',
            f'source_path: "{source}"',
            f"source_type: {source_type}",
            f"converted_at: {datetime.now(timezone.utc).isoformat()}",
            "converter: md_inbox_app",
            "pack_role: full",
            "---",
            "",
            f"# {source.stem}",
            "",
            markdown.strip(),
            "",
        ]
    )


def _render_brief(
    source: Path,
    source_type: str,
    markdown: str,
    full_path: Path,
    outline_path: Path,
    chunk_paths: list[Path],
    source_copy_path: Path,
    summary: str = "",
) -> str:
    # 有逐段摘要就放摘要；沒有才放開頭節錄，並且明講它不是摘要
    section = ["## Section Summary", "", summary] if summary else ["## Opening Excerpt (not a summary)", "", compact_preview(markdown)]
    return "\n".join(
        [
            f"# Brief: {source.stem}",
            "",
            "## How to use this pack",
            "",
            "Start here and read `outline.md` next. Do not paste or read `full.md` unless deeper evidence is required.",
            "",
            "## Source",
            "",
            f"- File: `{source}`",
            f"- Type: `{source_type}`",
            f"- Full local Markdown: `{full_path}`",
            f"- Outline: `{outline_path}`",
            f"- Original source copy: `{source_copy_path}`",
            f"- Chunks: `{len(chunk_paths)}`",
            "",
            *section,
            "",
        ]
    )


def _render_outline(source: Path, source_type: str, markdown: str, chunk_paths: list[Path]) -> str:
    headings = [line.strip() for line in markdown.splitlines() if line.lstrip().startswith("#")]
    if not headings:
        headings = ["No Markdown headings detected. Use chunk paths for targeted reading."]

    chunk_lines = [
        f"- `{_relative_chunk_path(path)}`"
        for path in chunk_paths
    ]
    return "\n".join(
        [
            "# Analysis Outline",
            "",
            f"- Source: `{source}`",
            f"- Type: `{source_type}`",
            f"- Chunk count: `{len(chunk_paths)}`",
            "",
            "## Detected Headings",
            "",
            *[f"- {heading}" for heading in headings[:80]],
            "",
            "## Chunk Map",
            "",
            *chunk_lines,
            "",
            "## Token-saving rule",
            "",
            "Read `brief.md` and this outline first. Open only the chunk files that match the question. Avoid `full.md` until necessary.",
            "",
        ]
    )


def _render_chunk(source: Path, index: int, total: int, chunk: str) -> str:
    return "\n".join(
        [
            f"# Chunk {index:03} / {total:03}: {source.stem}",
            "",
            chunk.strip(),
            "",
        ]
    )


def _render_ask_prompt(
    source: Path,
    brief_path: Path,
    outline_path: Path,
    chunk_paths: list[Path],
    full_path: Path,
    source_copy_path: Path,
) -> str:
    first_chunk = chunk_paths[0] if chunk_paths else "chunks/chunk-001.md"
    if not is_zh_hant():
        return "\n".join(
            [
                f"# Ask AI: {source.stem}",
                "",
                f"Analyze this pack and answer in {language_name()}.",
                "",
                "(Paths are relative to the folder that holds this file.)",
                "",
                "Read first:",
                f"- `{brief_path}`",
                f"- `{outline_path}`",
                "",
                "Do not read full.md first. Use it only when the brief, outline and chunks cannot answer.",
                "",
                "For evidence, open only the relevant chunk, for example:",
                f"- `{first_chunk}`",
                "",
                f"Full text: `{full_path}`",
                f"If the Markdown has no text layer, look at the original: `{source_copy_path}`",
                "",
            ]
        )
    return "\n".join(
        [
            f"# Ask Codex / Claude Code: {source.stem}",
            "",
            "請用繁體中文分析這份資料包。",
            "",
            "（以下路徑都相對於這個檔案所在的資料夾）",
            "",
            "請先讀：",
            f"- `{brief_path}`",
            f"- `{outline_path}`",
            "",
            "不要先讀 full.md，除非 brief / outline / chunks 無法回答問題。",
            "",
            "需要證據時，請只讀相關 chunk，例如：",
            f"- `{first_chunk}`",
            "",
            "完整原文只在必要時使用：",
            f"- `{full_path}`",
            "",
            "如果 Markdown 內容顯示沒有文字層、空白或掃描影像，請改讀原始檔副本並使用 OCR/vision：",
            f"- `{source_copy_path}`",
            "",
            "請輸出：",
            "1. 重點摘要",
            "2. 可行動建議",
            "3. 需要追查的細節",
            "4. 你實際讀取了哪些檔案",
            "",
        ]
    )


def _render_handoff_text(
    source: Path,
    ask_path: Path,
    brief_path: Path,
    outline_path: Path,
    source_copy_path: Path,
) -> str:
    if not is_zh_hant():
        return "\n".join(
            [
                f"Analyze this local analysis pack and answer in {language_name()}.",
                "",
                f"Start here: {ask_path}",
                f"Read first: {brief_path}",
                f"Then: {outline_path}",
                f"Original file, only if needed: {source_copy_path}",
                "",
                "Do not read full.md first. Use it only when brief.md, outline.md and the chunks cannot answer.",
            ]
        )
    return "\n".join(
        [
            "請用繁體中文分析這份本機 Analysis Pack。",
            "",
            f"入口提示：{ask_path}",
            f"先讀：{brief_path}",
            f"再讀：{outline_path}",
            f"必要時用 OCR/vision 讀原始檔副本：{source_copy_path}",
            "",
            "不要先讀 full.md；只有 brief.md / outline.md / chunks 無法回答時再讀 full.md。",
            f"來源檔案：{source}",
        ]
    )


def compact_preview(markdown: str, limit: int = 1800) -> str:
    text = " ".join(line.strip() for line in markdown.splitlines() if line.strip())
    if len(text) <= limit:
        return text or "No converted content was produced."
    return text[:limit].rstrip() + "\n\n[Preview truncated. Use outline.md and chunks for details.]"


def _relative_chunk_path(path: Path) -> str:
    try:
        return str(path.relative_to(path.parent.parent))
    except ValueError:
        return str(path)
