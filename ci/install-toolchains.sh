#!/bin/bash
# Linux x86_64 CI only: official archives pinned by independently checked SHA-256 and length.
# Android source metadata: https://dl.google.com/android/repository/repository2-3.xml
# NDK release: https://github.com/android/ndk/releases/tag/r30
# Temurin release asset (GitHub API includes archive SHA-256):
# https://github.com/adoptium/temurin21-binaries/releases/tag/jdk-21.0.13.1%2B2
set -euo pipefail
: "${RUNNER_TEMP:?Run on a Linux GitHub Actions runner}"
: "${GITHUB_ENV:?}"
: "${GITHUB_PATH:?}"
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { echo 'Unsupported CI runner' >&2; exit 1; }
root=$(mktemp -d "$RUNNER_TEMP/hotdogb-toolchains.XXXXXX")
mkdir -p "$root/downloads" "$root/sdk/platforms" "$root/sdk/build-tools" "$root/sdk/ndk" "$root/jdk"
fetch() {
  local name="$1" size="$2" hash="$3" url="$4"
  local path="$root/downloads/$name"
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --connect-timeout 20 --max-time 300 --retry 2 --max-filesize "$size" -o "$path" "$url"
  [ "$(stat -c %s "$path")" = "$size" ] || { echo "Archive size mismatch: $name" >&2; exit 1; }
  printf '%s  %s\n' "$hash" "$path" | sha256sum --strict -c -
}
fetch platform-35_r02.zip 64273788 0988cacad01b38a18a47bac14a0695f246bc76c1b06c0eeb8eb0dc825ab0c8e0 \
  https://dl.google.com/android/repository/platform-35_r02.zip
fetch build-tools_r35.0.1_linux.zip 61959297 5993499f3229a021b89f87088c57242aeefaa62316bf3d69da7de40bfd5350f1 \
  https://dl.google.com/android/repository/build-tools_r35.0.1_linux.zip
fetch android-ndk-r30-linux.zip 738633529 753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2 \
  https://dl.google.com/android/repository/android-ndk-r30-linux.zip
fetch jdk.tar.gz 207869899 bb8a93f9ae6e7a693b2b721e85dbeff26ae1a77447985a8d7afcdd9c7cf6222e \
  https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13.1_2.tar.gz
# Extract only after hashes have passed; all paths stay in runner-owned temporary storage.
unzip -q "$root/downloads/platform-35_r02.zip" -d "$root/sdk/platforms"
unzip -q "$root/downloads/build-tools_r35.0.1_linux.zip" -d "$root/sdk/build-tools"
mv "$root/sdk/build-tools/android-15" "$root/sdk/build-tools/35.0.1"
unzip -q "$root/downloads/android-ndk-r30-linux.zip" -d "$root/sdk/ndk"
mv "$root/sdk/ndk/android-ndk-r30" "$root/sdk/ndk/30.0.16248370"
tar -xzf "$root/downloads/jdk.tar.gz" --strip-components=1 -C "$root/jdk"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30\.0\.16248370$' "$root/sdk/ndk/30.0.16248370/source.properties"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*35\.0\.1$' "$root/sdk/build-tools/35.0.1/source.properties"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*2$' "$root/sdk/platforms/android-35/source.properties"
"$root/jdk/bin/java" -version 2>&1 | tee "$root/java-version.txt"
grep -F '21.0.13.1' "$root/java-version.txt"
"$root/sdk/ndk/30.0.16248370/toolchains/llvm/prebuilt/linux-x86_64/bin/clang++" --version
"$root/sdk/build-tools/35.0.1/aapt2" version
{
  printf 'ANDROID_SDK=%s\n' "$root/sdk"
  printf 'ANDROID_NDK_HOME=%s\n' "$root/sdk/ndk/30.0.16248370"
  printf 'JAVA_HOME=%s\n' "$root/jdk"
  printf 'BUILD_TOOLS=35.0.1\n'
  printf 'DEV_KEYSTORE=%s\n' "$root/dev-signing.keystore"
} >> "$GITHUB_ENV"
printf '%s\n' "$root/jdk/bin" >> "$GITHUB_PATH"
