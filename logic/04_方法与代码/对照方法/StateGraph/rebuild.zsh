#!/bin/zsh
# Install from pinned local wheels only; leave occupied destinations intact.
set -eu
base=${0:A:h}
cd "$base"
python=${PYTHON312:-/Library/Frameworks/Python.framework/Versions/3.12/bin/python3}
dest=${1:-.venv}
if [[ -e "$dest" || -L "$dest" ]]; then
    print -u2 "目标目录已存在，保留原内容。请为独立重建指定空闲路径。"
    exit 2
fi
"$python" -I -c 'import platform,sys; sys.exit(0 if sys.version_info[:2]==(3,12) and platform.machine()=="arm64" and sys.platform=="darwin" else "需要 macOS arm64 和 CPython 3.12")'
"$python" -I -m venv "$dest"
"$dest/bin/python" -I -m pip --isolated --disable-pip-version-check --no-cache-dir install --no-index --only-binary=:all: --find-links .cache/wheels --require-hashes -r requirements.lock
"$dest/bin/python" -I -m pip --isolated --disable-pip-version-check --no-cache-dir check
"$dest/bin/python" -IB offline.py check >/dev/null
"$dest/bin/python" -IB offline.py inputs >/dev/null
"$dest/bin/python" -IB offline.py tests

