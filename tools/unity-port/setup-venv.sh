#!/usr/bin/env sh
# Tạo .venv cạnh file này và cài requirements.txt (macOS / Linux / Git Bash).
#   sh tools/unity-port/setup-venv.sh
# Ưu tiên python3.12, không có thì python3 (Git Bash trên Windows: py -3.12 rồi python).
# Sau khi tạo, u2c.py tự chạy lại bằng python của .venv.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
VENV="$HERE/.venv"
REQ="$HERE/requirements.txt"

if command -v python3.12 >/dev/null 2>&1; then
    BASE="python3.12"
elif command -v py >/dev/null 2>&1 && py -3.12 -c "import sys" >/dev/null 2>&1; then
    BASE="py -3.12"
elif command -v python3 >/dev/null 2>&1; then
    BASE="python3"
    echo "Không thấy Python 3.12; dùng $(python3 --version 2>&1)"
elif command -v python >/dev/null 2>&1; then
    BASE="python"
    echo "Không thấy Python 3.12; dùng $(python --version 2>&1)"
else
    echo "Không tìm thấy Python. Cài Python 3.12 rồi chạy lại." >&2
    exit 1
fi

if [ ! -x "$VENV/bin/python" ] && [ ! -x "$VENV/Scripts/python.exe" ]; then
    echo "Tạo venv: $VENV"
    $BASE -m venv "$VENV"
fi

if [ -x "$VENV/bin/python" ]; then
    PY="$VENV/bin/python"
else
    PY="$VENV/Scripts/python.exe"
fi
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r "$REQ"
echo "Xong. Kiểm tra: python3 -B -P tools/unity-port/u2c.py test"
