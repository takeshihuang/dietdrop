from __future__ import annotations

import re
from pathlib import Path


UNSAFE_CHARS = re.compile(r"[:/\\?%*|\"<>]+")
WHITESPACE = re.compile(r"\s+")
SYSTEM_FILE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}


def safe_markdown_name(source_name: str) -> str:
    raw_name = UNSAFE_CHARS.sub(" ", source_name.strip())
    stem = Path(raw_name).stem
    cleaned = UNSAFE_CHARS.sub(" ", stem)
    cleaned = WHITESPACE.sub(" ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "untitled"
    return f"{cleaned}.md"


def unique_output_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / filename
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2
    while True:
        candidate = directory / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def unique_dir_path(directory: Path, name: str) -> Path:
    # 資料夾沒有副檔名：不能用 stem/with_suffix，否則「1.8 万 star」會被砍成「1」
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / name
    counter = 2
    while candidate.exists():
        candidate = directory / f"{name}-{counter}"
        counter += 1
    return candidate


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(path)


def is_user_source_file(path: Path) -> bool:
    return path.is_file() and not path.name.startswith(".") and path.name not in SYSTEM_FILE_NAMES
