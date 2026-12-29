#!/bin/sh
set -eu
umask 077
PATH=/usr/bin:/bin
export PATH
unset CDPATH
cd -P "$(dirname "$0")"
root=$(pwd -P)
for path in state runtime runs logs; do
  [ ! -L "$path" ] || exit 2
  if [ ! -e "$path" ]; then mkdir -m 700 "$path"; fi
  [ -d "$path" ] || exit 2
done
if [ ! -e .venv ] && [ ! -L .venv ]; then
  /usr/bin/env -i PATH=/usr/bin:/bin HOME="$root/state" TMPDIR="$root/state/" LANG=en_US.UTF-8 \
      /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -I -B \
      -m venv --without-pip --copies .venv
fi
[ ! -L .venv ] && [ ! -L .venv/bin ] && [ ! -L .venv/bin/python3 ] || exit 2
exec /usr/bin/env -i PATH=/usr/bin:/bin HOME="$root/state" CFFIXED_USER_HOME="$root/state" \
     TMPDIR="$root/state/" LANG=en_US.UTF-8 "$root/.venv/bin/python3" -I -S -B tools/verify.py "$@"
