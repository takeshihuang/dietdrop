"""定期整理：把用過的音訊檔移到垃圾桶。

佔空間的幾乎都是沒有字幕的影片下載來轉錄的音訊。逐字稿做好後就用不到了，需要時也能重新下載。
只動這一種檔案，Markdown 和使用者自己的原檔都不碰。
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from .mcp_server import full_content


# 走系統的垃圾桶功能，使用者可以在 Finder 放回原處。不透過 Finder，所以不會跳權限視窗。
TRASH_SCRIPT = """
function run(paths) {
  ObjC.import("Foundation");
  const manager = $.NSFileManager.defaultManager;
  return paths.filter((path) => manager.trashItemAtURLResultingItemURLError($.NSURL.fileURLWithPath(path), null, null)).length;
}
"""


def used_audio(outbox: Path, days: int, now: float | None = None) -> list[Path]:
    """逐字稿已經做好、而且做好超過指定天數的音訊檔。"""
    if not outbox.is_dir():
        return []
    limit = (time.time() if now is None else now) - days * 86400
    found: list[Path] = []
    for folder in (outbox, outbox / "archive"):
        if folder.is_symlink() or not folder.is_dir():
            continue
        for pack in folder.iterdir():
            media, transcript = pack / "media", pack / "transcript.md"
            if pack.is_symlink() or media.is_symlink() or not media.is_dir() or not transcript.is_file():
                continue
            # 看逐字稿的時間：下載工具會把音訊檔的時間設成影片上傳日
            if transcript.stat().st_mtime > limit or not full_content(pack):
                continue
            found += [path for path in media.glob("audio.*") if path.is_file() and not path.is_symlink()]
    return sorted(found)


def move_to_trash(paths: list[Path]) -> None:
    subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", TRASH_SCRIPT, *map(str, paths)],
        capture_output=True, check=False, timeout=120,
    )


def clean_audio(outbox: Path, days: int, trash: Callable[[list[Path]], None] = move_to_trash) -> dict[str, Any]:
    sizes = {path: path.stat().st_size for path in used_audio(outbox, days)}
    if sizes:
        trash(list(sizes))
    moved = [size for path, size in sizes.items() if not path.exists()]
    return {"count": len(moved), "mb": round(sum(moved) / 1_000_000), "failed": len(sizes) - len(moved)}
