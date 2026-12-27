#!/bin/bash
# Offline decoder and synthetic source only. Works on ARM64 and x86_64 hosts.
set -euo pipefail
cd "$(dirname "$0")"
K=${KEPYUR:-$PWD/third_party/kepyur/native}
[ -f "$K/dsp/video.h" ] || { echo "kepyur not found at $K: run ./fetch-kepyur.sh" >&2; exit 1; }
python3 verify-kepyur.py "$(dirname "$K")"
src=()
for f in video demod acquire burst_lock channel_filter deinterlace field_rhythm filter_colour fold line_draw \
         line_hold line_separator picture_filters sync_levels vert_sync spectrum combine log; do src+=("$K/dsp/$f.cpp"); done
W=${1:-host}
case "$W" in host|x86|android-offline|all) ;; *) echo "use host, android-offline or all; live RF disabled" >&2; exit 78;; esac
mkdir -p out
if [[ "$W" == host || "$W" == x86 || "$W" == all ]]; then
  "${CXX:-c++}" -std=c++20 -O3 -I"$K/dsp" -I"$K/tests" -o out/simbeats simbeats.cpp "${src[@]}" -pthread
  "${CXX:-c++}" -std=c++20 -O3 -I"$K/dsp" -o out/fpvrx_host fpvrx.cpp "${src[@]}" -pthread
fi
if [[ "$W" == android-offline || "$W" == all ]]; then
  : "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to an installed official Android NDK}"
  case "$(uname -s)" in Darwin) host=darwin-x86_64;; Linux) host=linux-x86_64;; *) echo 'Unsupported NDK host' >&2; exit 1;; esac
  tool="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android29-clang++"
  [ -x "$tool" ] || { echo "Android compiler missing: $tool" >&2; exit 1; }
  # PIE executable for Android's arm64-v8a ABI, not a Linux/glibc executable or kernel module.
  "$tool" -std=c++20 -O3 -fPIE -pie -static-libstdc++ -I"$K/dsp" -o out/fpvrx_android fpvrx.cpp "${src[@]}" -pthread -llog
fi
ls -l out
