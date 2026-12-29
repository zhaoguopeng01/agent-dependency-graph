#!/bin/sh
set -eu
umask 077
PATH=/usr/bin:/bin
export PATH
unset CDPATH
cd -P "$(dirname "$0")"
root=$(pwd -P)
[ -d state ] && [ ! -L state ] && [ ! -L .venv ] && [ ! -L .venv/bin ] && [ ! -L .venv/bin/python3 ] || exit 2
exec /usr/bin/env -i HOME="$root/state" CFFIXED_USER_HOME="$root/state" PATH=/usr/bin:/bin LANG=en_US.UTF-8 TMPDIR="$root/state/" "$root/.venv/bin/python3" -I -S -B tools/e2/run.py "$@"
