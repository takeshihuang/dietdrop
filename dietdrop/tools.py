"""尋找外部工具，以及回報進度。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path


SUPPORT_DIR = Path.home() / "Library" / "Application Support" / "DietDrop"
MANAGED_BIN = SUPPORT_DIR / "venv" / "bin"
HOMEBREW_BIN = Path("/opt/homebrew/bin")
EXTRA_BINS = (HOMEBREW_BIN, Path("/usr/local/bin"))


def prepare_path() -> None:
    """從 Finder 啟動時 PATH 只有 /usr/bin:/bin，這裡補上 App 自己的工具和 Homebrew。"""
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    front = [str(MANAGED_BIN)] if MANAGED_BIN.is_dir() else []
    back = [str(path) for path in EXTRA_BINS]
    merged = front + [p for p in parts if p not in front]
    merged += [p for p in back if p not in merged]
    os.environ["PATH"] = os.pathsep.join(merged)


def resolve_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for folder in EXTRA_BINS:
        if (folder / name).exists():
            return str(folder / name)
    return None


def progress(message: str, percent: float | None = None) -> None:
    """給介面看的進度。走 stderr，stdout 保留給最後的 JSON 結果。"""
    payload = {"message": message, "percent": percent}
    print(f"PROGRESS {json.dumps(payload, ensure_ascii=False)}", file=sys.stderr, flush=True)


def estimate_tokens(text: str) -> int:
    """粗估 token：中日韓每字約 1，其他約 4 字元 1。只用來比較大小，不是精準數字。"""
    cjk = sum(1 for ch in text if "\u3040" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7af")
    return cjk + (len(text) - cjk) // 4


def local_open(request, timeout: float):
    """連本機服務用。略過系統代理：公司網路或 VPN 的代理會把 127.0.0.1 也攔走。"""
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout)
