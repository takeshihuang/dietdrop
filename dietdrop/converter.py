from __future__ import annotations

from pathlib import Path

from .images import IMAGE_EXTENSIONS, image_to_markdown, ocr_pdf


TEXT_EXTENSIONS = {
    ".csv",
    ".json",
    ".log",
    ".md",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}


class DocumentConverter:
    def convert(self, source: Path) -> tuple[str, str]:
        if source.suffix.lower() in TEXT_EXTENSIONS:
            return source.read_text(encoding="utf-8", errors="replace"), source.suffix.lower().lstrip(".")

        if source.suffix.lower() in IMAGE_EXTENSIONS:
            return image_to_markdown(source)

        try:
            from markitdown import MarkItDown
        except ModuleNotFoundError:
            return self._missing_markitdown_message(source), "unsupported_missing_markitdown"

        try:
            result = MarkItDown(enable_plugins=False).convert(str(source))
        except Exception as exc:
            return self._conversion_failed_message(source, exc), "unsupported_conversion_failed"
        text_content = str(getattr(result, "text_content", "")).strip()
        if not text_content and source.suffix.lower() == ".pdf":
            try:
                text_content = ocr_pdf(source)
            except Exception:  # 掃描檔辨識失敗就照「沒有文字層」處理
                text_content = ""
        if not text_content:
            return self._empty_conversion_message(source), "empty_conversion_no_text_layer"
        return text_content, source.suffix.lower().lstrip(".")

    def _missing_markitdown_message(self, source: Path) -> str:
        return (
            f"# {source.name}\n\n"
            "MarkItDown is not installed in this Python environment, so this file was not converted yet.\n\n"
            "Install later with:\n\n"
            "```bash\n"
            "python3 -m pip install 'markitdown[all]'\n"
            "```\n"
        )

    def _conversion_failed_message(self, source: Path, error: Exception) -> str:
        return (
            f"# {source.name}\n\n"
            "This file could not be converted to Markdown by MarkItDown.\n\n"
            "The analysis pack was still created so the source file can be tracked locally.\n\n"
            "## Conversion error\n\n"
            "```text\n"
            f"{error}\n"
            "```\n"
        )

    def _empty_conversion_message(self, source: Path) -> str:
        return (
            f"# {source.name}\n\n"
            "MarkItDown completed, but no text content was produced.\n\n"
            "This usually means the source is a scanned PDF, image-only document, photo, or media file without an embedded text layer.\n\n"
            "Use OCR or vision on the original source file when analysis is required.\n"
        )
