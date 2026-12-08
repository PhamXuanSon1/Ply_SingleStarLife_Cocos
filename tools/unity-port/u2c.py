#!/usr/bin/env python3
"""Điểm vào của bộ tool port Unity → Cocos (package unity2cocos cạnh file này).

Chạy từ thư mục nào cũng được:
    python -B -P <đường dẫn tới>/tools/unity-port/u2c.py <lệnh> [tham số]
    python -B -P <đường dẫn tới>/tools/unity-port/u2c.py --help

Có thư mục .venv cạnh file này (tạo bằng setup-venv) thì tự chạy lại bằng python của venv.
Đặt U2C_NO_VENV=1 để bỏ qua venv.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, '.venv')


def _venv_python():
    for parts in (('Scripts', 'python.exe'), ('bin', 'python')):
        candidate = os.path.join(VENV, *parts)
        if os.path.isfile(candidate):
            return candidate
    return None


def _inside_venv():
    return os.path.normcase(os.path.abspath(sys.prefix)) == os.path.normcase(os.path.abspath(VENV))


def main():
    venv_python = _venv_python()
    if venv_python and not _inside_venv() and not os.environ.get('U2C_NO_VENV'):
        return subprocess.call([venv_python, '-B', '-P', os.path.abspath(__file__)] + sys.argv[1:])
    # -P bỏ thư mục của script khỏi sys.path, nên tự thêm thư mục tool (không thêm cwd).
    sys.path.insert(0, HERE)
    from unity2cocos.__main__ import main as cli_main
    return cli_main(sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
