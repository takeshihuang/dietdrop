"""安裝精靈：檢查缺什麼、建議這台電腦跑得動的模型、按一下就安裝。

所有 Python 套件都裝在 App 自己的資料夾（SUPPORT_DIR/venv），不動使用者的系統 Python。
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .i18n import t
from .local_ai import inspect_local_ai
from .summarizer import lmstudio_models
from .video_pack import WHISPER_REPO, whisper_model_path
from .tools import MANAGED_BIN, SUPPORT_DIR, local_open, progress, resolve_tool


GB = 1024**3
OLLAMA_HOST = "http://127.0.0.1:11434"
OLLAMA_ZIP = "https://ollama.com/download/Ollama-darwin.zip"
OLLAMA_TEAM_ID = "3MU9H2V9Y9"  # Ollama 官方的 Apple 開發者編號，下載後核對
DISK_RESERVE_GB = 5.0

PIP_COMPONENTS = {
    "base": ["markitdown[all]>=0.1.5,<0.2", "yt-dlp[default]", "deno", "imageio-ffmpeg"],
    "ocr": ["ocrmac>=1,<2", "pypdfium2"],
    "speech": ["mlx-whisper>=0.4.3,<0.5"],
}
COMPONENT_SIZE_GB = {"base": 0.7, "ocr": 0.1, "speech": 2.6, "ollama": 0.8}

# 大小取自 ollama.com/library/gemma3/tags（2026-12）。
# 4b 是實測過摘要堪用的最小款；更小的不列，免得使用者裝了才發現摘要不能看
MODELS = (
    {"name": "gemma3:4b", "size_gb": 3.4},
    {"name": "gemma3:12b", "size_gb": 8.2},
    {"name": "gemma3:27b", "size_gb": 17.0},
)


def rate_model(size_gb: float, memory_gb: float) -> str:
    """good：順；tight：跑得動但會擠到其他程式；too_big：別裝。

    估算方式：模型大小 ×1.2 再加 1GB 工作空間，不超過記憶體一半算順，不超過四分之三算勉強。
    """
    need = size_gb * 1.2 + 1
    if need <= memory_gb * 0.5:
        return "good"
    return "tight" if need <= memory_gb * 0.75 else "too_big"


def recommend_models(memory_gb: float, free_disk_gb: float) -> dict[str, Any]:
    """只回傳這台跑得動的模型；一個都沒有時 options 是空的，介面會說明不裝也能轉檔。"""
    options = []
    for model in MODELS:
        fit = rate_model(model["size_gb"], memory_gb)
        if fit != "too_big":
            options.append({**model, "fit": fit, "disk_ok": free_disk_gb >= model["size_gb"] + DISK_RESERVE_GB})
    good = [option["name"] for option in options if option["fit"] == "good"]
    return {"recommended": good[-1] if good else "", "options": options}


def hardware() -> dict[str, Any]:
    try:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GB
    except (ValueError, OSError):
        memory = 8.0
    chip = platform.machine()
    try:
        result = subprocess.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], text=True, capture_output=True, check=False)
        chip = result.stdout.strip() or chip
    except FileNotFoundError:
        pass
    return {
        "chip": chip,
        "apple_silicon": platform.machine() == "arm64",
        "memory_gb": round(memory),
        "free_disk_gb": round(shutil.disk_usage(Path.home()).free / GB, 1),
    }


def environment_status() -> dict[str, Any]:
    machine = hardware()
    ai = inspect_local_ai()
    local_models = ai["models"] + lmstudio_models()
    models = recommend_models(machine["memory_gb"], machine["free_disk_gb"])
    base_ok = _has_module("markitdown") and bool(resolve_tool("yt-dlp")) and bool(resolve_tool("ffmpeg"))
    speech_ok = _has_module("mlx_whisper") or _has_module("whisper")
    components = [
        {"id": "base", "installed": base_ok, "required": True, "supported": True},
        {"id": "ocr", "installed": _has_module("ocrmac") and _has_module("pypdfium2"), "required": False, "supported": True},
        {"id": "speech", "installed": speech_ok, "required": False, "supported": machine["apple_silicon"]},
        {"id": "ollama", "installed": ai["ollama_installed"], "required": False, "supported": True},
    ]
    for component in components:
        component["size_gb"] = COMPONENT_SIZE_GB[component["id"]]
        component["disk_ok"] = machine["free_disk_gb"] >= component["size_gb"] + 1
    return {
        "hardware": machine,
        "components": components,
        "models": models,
        "installed_models": local_models,
        "selected_model": ai["selected_model"] or next(iter(local_models), ""),
        "ready": base_ok,
    }


def install_component(component: str) -> dict[str, Any]:
    if component in PIP_COMPONENTS:
        _install_python_packages(component)
    elif component == "ollama":
        _install_ollama()
    else:
        raise ValueError(f"Unknown component: {component}")
    return {"component": component, "status": "installed"}


def _install_python_packages(component: str) -> None:
    uv = SUPPORT_DIR / "bin" / "uv"
    python = MANAGED_BIN / "python3"
    if not uv.exists() or not python.exists():
        raise RuntimeError("App Python environment is missing; run bootstrap.sh first")
    packages = PIP_COMPONENTS[component]
    progress(t(f"下載並安裝：{', '.join(packages)}", f"Installing: {', '.join(packages)}"))
    # --no-cache：快取會多佔一份硬碟空間
    result = subprocess.run(
        [str(uv), "pip", "install", "--no-cache", "--upgrade", "--python", str(python), *packages],
        text=True, capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-600:])
    if component == "base":
        _link_ffmpeg(python)
        (SUPPORT_DIR / "yt-dlp-updated").touch()
    if component == "speech":
        progress(t("下載語音模型，約 1.6 GB", "Downloading the speech model, about 1.6 GB"))
        script = "import sys; from huggingface_hub import snapshot_download; snapshot_download(sys.argv[1], local_dir=sys.argv[2])"
        target = SUPPORT_DIR / "models" / "whisper-large-v3-turbo"
        partial = target.with_name(target.name + ".partial")
        if whisper_model_path() == WHISPER_REPO:  # 電腦裡已經有就不重複下載
            result = subprocess.run(
                [str(python), "-c", script, WHISPER_REPO, str(partial)],
                text=True, capture_output=True, check=False,
            )
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip()[-600:])
            partial.rename(target)  # 下載完整才換成正式名稱，中斷時不會誤用半個模型


def refresh_ytdlp(max_age_hours: float) -> bool:
    """影片網站常改版，舊的 yt-dlp 會突然抓不到。太久沒更新就更新一次；失敗不影響使用。"""
    uv, python, stamp = SUPPORT_DIR / "bin" / "uv", MANAGED_BIN / "python3", SUPPORT_DIR / "yt-dlp-updated"
    if not uv.exists() or not python.exists():
        return False
    if stamp.exists() and time.time() - stamp.stat().st_mtime < max_age_hours * 3600:
        return False
    progress(t("更新影片下載工具", "Updating the video downloader"))
    try:
        result = subprocess.run(
            [str(uv), "pip", "install", "--no-cache", "--upgrade", "--python", str(python), "yt-dlp[default]"],
            capture_output=True, check=False, timeout=180,
        )
    except subprocess.TimeoutExpired:
        return False
    if result.returncode == 0:
        stamp.touch()
    return result.returncode == 0


def _link_ffmpeg(python: Path) -> None:
    """套件裡的 ffmpeg 檔名帶版本號，連成 ffmpeg 讓其他工具找得到。"""
    result = subprocess.run(
        [str(python), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True, capture_output=True, check=True,
    )
    link = MANAGED_BIN / "ffmpeg"
    link.unlink(missing_ok=True)
    link.symlink_to(result.stdout.strip())


def _install_ollama() -> None:
    if not inspect_local_ai()["ollama_installed"]:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "ollama.zip"
            _download(OLLAMA_ZIP, archive, t("下載 Ollama", "Downloading Ollama"))
            subprocess.run(["/usr/bin/ditto", "-xk", str(archive), tmp], check=True, capture_output=True)
            app = Path(tmp) / "Ollama.app"
            _verify_ollama(app)
            target = Path("/Applications")
            if not os.access(target, os.W_OK):
                target = Path.home() / "Applications"
                target.mkdir(exist_ok=True)
            if not (target / "Ollama.app").exists():
                subprocess.run(["/usr/bin/ditto", str(app), str(target / "Ollama.app")], check=True, capture_output=True)
    _start_ollama()


def _verify_ollama(app: Path) -> None:
    valid = subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], capture_output=True, check=False)
    signer = subprocess.run(["/usr/bin/codesign", "-dv", str(app)], text=True, capture_output=True, check=False)
    if valid.returncode != 0 or f"TeamIdentifier={OLLAMA_TEAM_ID}" not in signer.stderr:
        raise RuntimeError(t("下載的 Ollama 簽章不對，沒有安裝。", "The downloaded Ollama app failed its signature check and was not installed."))


def ollama_app() -> Path | None:
    return next((app for app in (Path("/Applications/Ollama.app"), Path.home() / "Applications/Ollama.app") if app.is_dir()), None)


def wake_ollama() -> None:
    """重開機後 Ollama 可能沒開；有裝就幫忙打開，打不開也不影響轉檔。"""
    if ollama_app() is not None:
        try:
            _start_ollama()
        except RuntimeError:
            pass


def _start_ollama() -> None:
    if _ollama_running():
        return
    progress(t("啟動 Ollama", "Starting Ollama"))
    subprocess.run(["/usr/bin/open", "-g", str(ollama_app() or "/Applications/Ollama.app")], capture_output=True, check=False)
    for _ in range(40):
        if _ollama_running():
            return
        time.sleep(1)
    raise RuntimeError(t("Ollama 沒有啟動，請手動打開一次再試。", "Ollama did not start. Open it once by hand, then try again."))


def _ollama_running() -> bool:
    try:
        with local_open(f"{OLLAMA_HOST}/api/version", 2):
            return True
    except OSError:
        return False


def install_model(model: str) -> dict[str, Any]:
    """透過 Ollama 下載模型，邊下載邊回報百分比。"""
    _start_ollama()
    request = urllib.request.Request(
        f"{OLLAMA_HOST}/api/pull", data=json.dumps({"model": model}).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    try:
        with local_open(request, 600) as response:
            read_pull_stream(response, model)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(exc.read().decode("utf-8", "replace")[:300]) from exc
    return {"status": "installed", "model": model}


def read_pull_stream(lines, model: str) -> None:
    last = -1
    succeeded = False
    for raw in lines:
        event = json.loads(raw)
        if event.get("error"):
            raise RuntimeError(str(event["error"]))
        succeeded = succeeded or event.get("status") == "success"
        total = event.get("total") or 0
        percent = int((event.get("completed") or 0) / total * 100) if total else None
        if percent is not None and percent != last:
            last = percent
            progress(t(f"下載模型 {model}", f"Downloading {model}"), percent)
    if not succeeded:
        raise RuntimeError(t("模型下載中斷，再按一次會接著下載。", "The download stopped. Try again to resume."))


def _download(url: str, target: Path, label: str) -> None:
    """用系統內建的 curl：python.org 版的 Python 常缺憑證，HTTPS 會失敗。"""
    process = subprocess.Popen(
        ["/usr/bin/curl", "-fL", "--proto", "=https", "--retry", "3", "--progress-bar", "-o", str(target), url],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    text, last = "", -1
    while block := process.stderr.read1(4096):  # 進度列用 \r 更新，不能一行一行讀
        text = (text + block.decode("utf-8", "replace"))[-400:]
        found = re.findall(r"(\d+)\.\d%", text)
        if found and int(found[-1]) != last:
            last = int(found[-1])
            progress(label, last)
    if process.wait() != 0:
        raise RuntimeError(t("下載失敗，請檢查網路後再試。", "The download failed. Check your connection and try again."))


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def mcp_command() -> list[str]:
    return [sys.executable, "-B", str(Path(__file__).resolve().parent / "mcp_server.py")]


def mcp_config() -> dict[str, Any]:
    """手動連線用的設定。路徑含空白，所以交給 shlex 加引號。"""
    command = mcp_command()
    shell = shlex.join(command)
    return {
        "claude_code": f"claude mcp add --scope user dietdrop -- {shell}",
        "codex": f"codex mcp add dietdrop -- {shell}",
        "json": json.dumps({"mcpServers": {"dietdrop": {"command": command[0], "args": command[1:]}}}, ensure_ascii=False, indent=2),
        # 從「下載」資料夾直接打開時，macOS 會把 App 放到臨時路徑，重開就失效
        "stable_path": "/AppTranslocation/" not in command[-1] and not command[-1].startswith("/Volumes/"),
    }
