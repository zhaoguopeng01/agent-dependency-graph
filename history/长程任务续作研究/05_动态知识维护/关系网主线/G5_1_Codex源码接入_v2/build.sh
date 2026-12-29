#!/bin/sh
set -eu
R=$(pwd -P)
case "$R" in /private/tmp/g51src_*) ;; *) echo "isolated build required" >&2; exit 1 ;; esac
cd "$R/work/codex-rs"
exec /usr/bin/env -i HOME="$R/home" CFFIXED_USER_HOME="$R/home" TMPDIR="$R/scratch/" \
  CARGO_HOME="$R/cargo-home" CARGO_NET_OFFLINE=true CARGO_TARGET_DIR="$R/target" \
  PATH="$R/compiler/bin:$R/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  CC=/usr/bin/clang CXX=/usr/bin/clang++ SDKROOT="$(/usr/bin/xcrun --show-sdk-path)" \
  CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_INCREMENTAL=false \
  MACOSX_DEPLOYMENT_TARGET=14.0 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  CLANG_MODULE_CACHE_PATH="$R/scratch/clang" LANG=en_US.UTF-8 \
  "$R/compiler/bin/cargo" build --frozen -j 6 -p codex-cli --bin codex
