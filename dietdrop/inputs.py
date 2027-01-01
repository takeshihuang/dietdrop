"""一個窗口收所有東西：檔案、資料夾、網址都從這裡進來，自動決定怎麼處理。"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .analysis_pack import build_analysis_pack
from .i18n import t
from .images import IMAGE_EXTENSIONS
from .mcp_server import full_content, overview
from .paths import is_user_source_file
from .setup_env import refresh_ytdlp, wake_ollama
from .summarizer import OllamaSummarizer
from .tools import estimate_tokens, progress
from .url_router import classify_url
from .video_pack import build_media_file_pack, build_video_pack
from .webpage_pack import build_webpage_pack


MEDIA_EXTENSIONS = {
    ".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi",
    ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus", ".aiff",
}
MAX_FOLDER_FILES = 200
# 拖進來的資料夾裡，這些目錄通常不是使用者要的內容
SKIP_DIRS = {"node_modules", "__pycache__", "venv"}


def is_url(value: str) -> bool:
    return value.strip().lower().startswith(("http://", "https://"))


def input_kind(value: str) -> str:
    """url 類：youtube / video / webpage；檔案類：image / media / document。"""
    if is_url(value):
        return classify_url(value)
    suffix = Path(value).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    return "media" if suffix in MEDIA_EXTENSIONS else "document"


def expand_inputs(values: list[str]) -> dict[str, Any]:
    """把資料夾攤成檔案，並標好種類；介面靠種類決定要不要先跳圖片提醒。"""
    items: list[dict[str, str]] = []
    skipped = 0
    for value in values:
        value = value.strip()
        if not value:
            continue
        if is_url(value):
            items.append({"input": value, "kind": input_kind(value), "name": value})
            continue
        path = Path(value).expanduser()
        if path.is_dir():
            files, extra = _files_in(path)
            skipped += extra
        else:
            files = [path] if path.is_file() else []
            skipped += 0 if files else 1
        items += [{"input": str(file), "kind": input_kind(str(file)), "name": file.name} for file in files]
    return {"items": items, "skipped": skipped}


def _files_in(folder: Path) -> tuple[list[Path], int]:
    found: list[Path] = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        found += [Path(root) / name for name in sorted(names) if is_user_source_file(Path(root) / name)]
    return found[:MAX_FOLDER_FILES], max(0, len(found) - MAX_FOLDER_FILES)


def process_input(value: str, outbox: Path, summarizer: OllamaSummarizer | None = None) -> dict[str, Any]:
    kind = input_kind(value)
    if summarizer is not None and not summarizer.model.startswith("lmstudio/"):
        wake_ollama()
    if is_url(value):
        if kind == "webpage":
            progress(t("抓取網頁", "Fetching the page"))
            result = build_webpage_pack(value, outbox, summarizer=summarizer)
            problem = "" if result["fetch_status"] == "fetched" else "web_failed"
        else:
            refresh_ytdlp(max_age_hours=24 * 7)
            result = build_video_pack(value, outbox, summarizer=summarizer)
            problem = _transcript_problem(result)
            if problem == "video_failed" and refresh_ytdlp(max_age_hours=1):
                shutil.rmtree(result["pack_dir"], ignore_errors=True)  # 剛建立的失敗空包
                result = build_video_pack(value, outbox, summarizer=summarizer)
                problem = _transcript_problem(result)
    else:
        source = Path(value).expanduser()
        if not source.is_file():
            raise FileNotFoundError(t(f"找不到檔案：{source}", f"File not found: {source}"))
        if not _can_read(source):
            raise PermissionError("NO_FILE_ACCESS")
        if kind == "media":
            result = build_media_file_pack(source, outbox, summarizer=summarizer)
            problem = _transcript_problem(result)
        else:
            progress(t("轉換文件", "Converting the document"))
            result = build_analysis_pack(source, outbox, summarizer=summarizer)
            problem = "" if result["readable"] else ("image_no_text" if kind == "image" else "document_unreadable")

    pack_dir = Path(result["pack_dir"])
    return {
        "input": value,
        "kind": kind,
        "title": pack_dir.name,
        "pack_dir": str(pack_dir),
        "overview": overview(pack_dir),
        "content": full_content(pack_dir),
        "summary_status": result.get("summary_status", "not_requested"),
        "reused": result.get("status") == "video_pack_exists",
        "problem": problem,
        "detail": _problem_detail(result) if problem else "",
        **token_savings(pack_dir),
    }


def token_savings(pack_dir: Path) -> dict[str, int]:
    """全文和「AI 先讀的入口檔」各約多少 token，讓使用者看到差別。"""
    full = next((pack_dir / name for name in ("transcript.md", "full.md") if (pack_dir / name).is_file()), None)
    entry = [pack_dir / name for name in ("brief.md", "outline.md", "transcript-summary.md") if (pack_dir / name).is_file()]
    return {
        "full_tokens": estimate_tokens(full.read_text(encoding="utf-8")) if full else 0,
        "entry_tokens": sum(estimate_tokens(path.read_text(encoding="utf-8")) for path in entry),
    }


def _transcript_problem(result: dict[str, Any]) -> str:
    if result.get("transcript_chunks"):
        return ""
    status = str(result.get("transcript_status"))
    if status == "whisper_not_installed":
        return "speech_missing"
    return "video_failed" if str(result.get("audio_status")) != "local_file" else "transcribe_failed"


def _problem_detail(result: dict[str, Any]) -> str:
    for key in ("fetch_status", "audio_status", "transcript_status", "source_type"):
        value = str(result.get(key) or "")
        if "failed" in value or "missing" in value:
            return value[:400]
    return ""


def _can_read(path: Path) -> bool:
    """macOS 沒放行時，要真的打開才知道。"""
    try:
        with path.open("rb") as file:
            file.read(1)
    except PermissionError:
        return False
    return True
