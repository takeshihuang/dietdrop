from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .converter import DocumentConverter
from .paths import atomic_write_text, safe_markdown_name, unique_dir_path, unique_output_path
from .summarizer import OllamaSummarizer


@dataclass(frozen=True)
class PipelineConfig:
    outbox: Path
    obsidian_inbox: Path | None = None
    summarize_on_convert: bool = False


@dataclass(frozen=True)
class PipelineResult:
    source: Path
    output_path: Path
    obsidian_path: Path | None
    status: str
    summary_status: str


class ConversionPipeline:
    def __init__(
        self,
        config: PipelineConfig,
        converter: DocumentConverter | None = None,
        summarizer: OllamaSummarizer | None = None,
    ) -> None:
        self.config = config
        self.converter = converter or DocumentConverter()
        self.summarizer = summarizer or OllamaSummarizer()

    def process(self, source: Path) -> PipelineResult:
        markdown, source_type = self.converter.convert(source)
        if self.config.summarize_on_convert:
            summary, summary_status, summary_model = self.summarizer.summarize(markdown)
        else:
            summary, summary_status, summary_model = "", "pending_manual_refresh", ""

        output_path = unique_output_path(self.config.outbox, safe_markdown_name(source.name))
        content = self._render_markdown(
            source=source,
            source_type=source_type,
            converted_markdown=markdown,
            summary=summary,
            summary_status=summary_status,
            summary_model=summary_model,
        )
        atomic_write_text(output_path, content)

        return PipelineResult(source, output_path, None, "converted", summary_status)

    def _render_markdown(
        self,
        source: Path,
        source_type: str,
        converted_markdown: str,
        summary: str,
        summary_status: str,
        summary_model: str,
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        parts = [
            "---",
            f'source_file: "{source.name}"',
            f'source_path: "{source}"',
            f"source_type: {source_type}",
            f"converted_at: {now}",
            "converter: md_inbox_app",
            "status: converted",
            f"summary_status: {summary_status}",
            f"summary_model: {summary_model or 'none'}",
            "---",
            "",
            f"# {source.stem}",
            "",
        ]
        if summary:
            parts.extend(["## 快速摘要", "", summary, ""])
        parts.extend(["## 轉換內容", "", converted_markdown.strip(), ""])
        return "\n".join(parts)


def import_to_obsidian(markdown_path: Path, obsidian_inbox: Path) -> Path:
    destination = unique_output_path(obsidian_inbox, markdown_path.name)
    content = markdown_path.read_text(encoding="utf-8")
    atomic_write_text(destination, content)
    return destination


# 只匯內容檔；chunks、outline、ask-codex 是給 AI 導覽用的，進 Obsidian 只會變成重複筆記
OBSIDIAN_PACK_FILES = ("brief.md", "metadata.md", "full.md", "transcript.md")


def import_pack_to_obsidian(pack_path: Path, obsidian_inbox: Path) -> Path:
    destination = unique_dir_path(obsidian_inbox, pack_path.name)
    destination.mkdir(parents=True, exist_ok=True)
    for name in OBSIDIAN_PACK_FILES:
        if (pack_path / name).is_file():
            shutil.copy2(pack_path / name, destination / name)
    return destination
