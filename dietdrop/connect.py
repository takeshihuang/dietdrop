"""把 DietDrop 接到使用者電腦上的 AI 工具，讓他不用碰終端機或設定檔。

只在使用者按下「連接」時才動手，而且只加自己這一筆；改設定檔前先備份。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .i18n import t
from .paths import atomic_write_text
from .setup_env import mcp_config, mcp_command


SERVER_NAME = "dietdrop"
# 打開 AI 並把提示詞填進對話框的連結，照順序試。這些連結只填字，不會自動送出。
PROMPT_LINKS = {
    "claude_code": ("claude-cli://open?q={}", "claude://code/new?q={}"),
    "codex": ("codex://new?prompt={}",),
    "claude_desktop": ("claude://claude.ai/new?q={}",),
    "cursor": ("cursor://anysphere.cursor-deeplink/prompt?text={}",),
    "antigravity": ("antigravity://open?prompt={}",),
}
# 連結打不開時，至少把程式叫出來讓使用者自己貼
FALLBACK_APPS = {"antigravity": "Antigravity IDE"}


def _cli(name: str) -> str | None:
    """從 Finder 啟動時 PATH 很短，所以連常見安裝位置一起找。"""
    home = Path.home()
    folders = (home / ".local/bin", home / ".claude/local", home / ".npm-global/bin", home / ".bun/bin", home / ".volta/bin",
               Path("/Applications/Codex.app/Contents/Resources"), Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin"))
    return shutil.which(name, path=os.pathsep.join([os.environ.get("PATH", ""), *map(str, folders)]))


def _app(*names: str) -> bool:
    return any(Path(folder, f"{name}.app").exists() for name in names for folder in ("/Applications", Path.home() / "Applications"))


def _json_targets() -> dict[str, tuple[Path, bool]]:
    """設定檔位置，以及這個工具有沒有裝。"""
    desktop = Path.home() / "Library/Application Support/Claude"
    cursor = Path.home() / ".cursor"
    antigravity = Path.home() / ".gemini/config/mcp_config.json"  # App、IDE、agy 共用這一份
    return {
        "claude_desktop": (desktop / "claude_desktop_config.json", desktop.is_dir()),
        "cursor": (cursor / "mcp.json", cursor.is_dir() and _app("Cursor")),
        "antigravity": (antigravity, _app("Antigravity", "Antigravity IDE") or bool(_cli("agy"))),
    }


def ai_tools() -> dict[str, Any]:
    home = Path.home()
    tools = [
        {"id": "claude_code", "found": bool(_cli("claude")), "connected": _in_json(home / ".claude.json")},
        {"id": "codex", "found": bool(_cli("codex")), "connected": _in_codex(home)},
    ]
    for name, (config, found) in _json_targets().items():
        tools.append({"id": name, "found": found, "connected": _in_json(config)})
    for tool in tools:
        tool["needs_restart"] = tool["id"] == "claude_desktop" and tool["connected"] and _claude_desktop_needs_restart()
    return {"tools": tools, **mcp_config()}


def connect_ai(target: str) -> dict[str, Any]:
    if not mcp_config()["stable_path"]:
        raise RuntimeError("MOVE_APP_FIRST")
    if target in ("claude_code", "codex"):
        _connect_cli("claude" if target == "claude_code" else "codex")
    elif target in _json_targets():
        _connect_json(_json_targets()[target][0])
    else:
        raise ValueError(f"Unknown AI tool: {target}")
    return {"id": target, "connected": True}


def ask_ai(target: str, prompt: str) -> dict[str, Any]:
    """打開 AI，把提示詞帶過去。"""
    if target not in PROMPT_LINKS:
        raise ValueError(f"Unknown AI tool: {target}")
    attempts = [[link.format(quote(prompt, safe=""))] for link in PROMPT_LINKS[target]]
    if target in FALLBACK_APPS:
        attempts.append(["-a", FALLBACK_APPS[target]])
    # 沒有程式認得這種連結時，open 會回傳失敗
    for arguments in attempts:
        if subprocess.run(["/usr/bin/open", *arguments], capture_output=True, check=False).returncode == 0:
            return {"id": target, "opened": True}
    return {"id": target, "opened": False}


def _connect_cli(name: str) -> None:
    program = _cli(name)
    if program is None:
        raise RuntimeError(t(f"找不到 {name}", f"{name} was not found"))
    scope = ["--scope", "user"] if name == "claude" else []
    # node 寫的工具要在 PATH 找得到 node
    env = {**os.environ, "PATH": os.pathsep.join([str(Path(program).parent), os.environ.get("PATH", "")])}
    # 先移除舊的再加：App 換位置後重按一次就能修好；本來就沒有時會失敗，不用理會
    subprocess.run([program, "mcp", "remove", *scope, SERVER_NAME], capture_output=True, check=False, env=env, cwd=Path.home())
    result = subprocess.run(
        [program, "mcp", "add", *scope, SERVER_NAME, "--", *mcp_command()],
        text=True, capture_output=True, check=False, env=env, cwd=Path.home(),
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[-400:])


def _connect_json(path: Path) -> None:
    config: Any = {}
    if path.exists() and path.read_text(encoding="utf-8").strip():
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise RuntimeError(t(f"設定檔格式有誤，沒有更動：{path}", f"The config file is not valid JSON and was left alone: {path}")) from exc
        if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
            raise RuntimeError(t(f"看不懂這個設定檔，沒有更動：{path}", f"The config file has an unexpected shape and was left alone: {path}"))
        shutil.copy2(path, path.with_name(f"{path.name}.dietdrop-backup"))
    command = mcp_command()
    config.setdefault("mcpServers", {})[SERVER_NAME] = {"command": command[0], "args": command[1:]}
    atomic_write_text(path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")


def _in_json(path: Path) -> bool:
    try:
        return _is_current(json.loads(path.read_text(encoding="utf-8"))["mcpServers"][SERVER_NAME])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _in_codex(home: Path) -> bool:
    try:
        return _is_current(tomllib.loads((home / ".codex/config.toml").read_text(encoding="utf-8"))["mcp_servers"][SERVER_NAME])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _is_current(entry: dict[str, Any]) -> bool:
    """設定要指向現在這個 App 才算連接；App 搬過位置就會再出現「連接」按鈕。"""
    return [entry["command"], *entry.get("args", [])] == mcp_command()


def _claude_desktop_needs_restart() -> bool:
    """Claude Desktop 只在啟動時載入 MCP。它開著、底下卻沒有我們的伺服器，就是還沒重開。"""
    result = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,command="], text=True, capture_output=True, check=False)
    return needs_restart(result.stdout, "/Claude.app/Contents/MacOS/Claude")


def needs_restart(processes: str, app: str) -> bool:
    rows = [line.split(None, 2) for line in processes.splitlines()]
    rows = [row for row in rows if len(row) == 3]
    parents = {pid: parent for pid, parent, _ in rows}
    running = {pid for pid, _, command in rows if command.endswith(app)}
    for pid, _, command in rows:
        if "dietdrop/mcp_server.py" not in command:
            continue
        while pid in parents:
            if pid in running:
                return False
            pid = parents[pid]
    return bool(running)
