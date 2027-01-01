#!/bin/sh
# 建立 App 自己的 Python 環境。使用者不需要先裝 Python 或 Homebrew。
# 全部放在 ~/Library/Application Support/Markdown Inbox，刪掉那個資料夾就等於移除。
set -eu
SUPPORT="$HOME/Library/Application Support/Markdown Inbox"
UV="$SUPPORT/bin/uv"
VENV="$SUPPORT/venv"
mkdir -p "$SUPPORT/bin"

if [ ! -x "$UV" ]; then
  INSTALLER="$(mktemp -t uv-install)"
  trap 'rm -f "$INSTALLER"' EXIT
  /usr/bin/curl -fsSL --proto '=https' https://astral.sh/uv/install.sh -o "$INSTALLER"
  UV_INSTALL_DIR="$SUPPORT/bin" UV_NO_MODIFY_PATH=1 /bin/sh "$INSTALLER" >&2
fi
if [ ! -x "$VENV/bin/python3" ]; then
  UV_PYTHON_INSTALL_DIR="$SUPPORT/python" "$UV" venv --python 3.12 --managed-python "$VENV" >&2
fi
