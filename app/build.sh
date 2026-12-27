#!/bin/bash
# Build rootless offline viewer with the ARM64 decoder embedded in one APK.
set -euo pipefail
cd "$(dirname "$0")"
SDK=${ANDROID_SDK:-$HOME/android-sdk}; BT="$SDK/build-tools/${BUILD_TOOLS:-35.0.1}"; JAR="$SDK/platforms/android-35/android.jar"
[ -f "$JAR" ] && [ -x "$BT/aapt2" ] && [ -x "$BT/apksigner" ] || { echo 'Missing Android SDK platform-35 / build-tools 35.0.1' >&2; exit 1; }
[ -f ../rx/out/fpvrx_android ] || { echo 'Build rx android-offline first' >&2; exit 1; }
name=${APK_VERSION_NAME:-0.1-dev}; code=${APK_VERSION_CODE:-1}
[[ "$name" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?-dev(\.[0-9]+)?$ && "$code" =~ ^[1-9][0-9]{0,9}$ ]] || { echo 'only DEV APK version fields allowed' >&2; exit 1; }
(( code <= 2100000000 )) || { echo 'APK versionCode out of bounds' >&2; exit 1; }
build=$(mktemp -d "${TMPDIR:-/tmp}/hotdogb-apk.XXXXXX")
trap 'rm -rf "$build"' EXIT
mkdir -p "$build/classes" "$build/dex" ../rx/out
"$BT/aapt2" link -o "$build/base.apk" --manifest AndroidManifest.xml -I "$JAR" --min-sdk-version 29 --target-sdk-version 35 --replace-version --version-name "$name" --version-code "$code"
sources=(); while IFS= read -r -d '' f; do sources+=("$f"); done < <(find src -name '*.java' -print0)
javac --release 11 -classpath "$JAR" -d "$build/classes" "${sources[@]}"
classes=(); while IFS= read -r -d '' f; do classes+=("$f"); done < <(find "$build/classes" -name '*.class' -print0)
"$BT/d8" --min-api 29 --lib "$JAR" --output "$build/dex" "${classes[@]}"
cp "$build/base.apk" "$build/unsigned.apk"
python3 - "$build" <<'PY'
import sys, zipfile
from pathlib import Path
root=Path(sys.argv[1]); binary=Path('../rx/out/fpvrx_android')
with zipfile.ZipFile(root/'unsigned.apk', 'a', compression=zipfile.ZIP_STORED) as z:
    z.write(root/'dex/classes.dex','classes.dex')
    z.write(binary,'lib/arm64-v8a/libfpvrx_exec.so')
PY
"$BT/zipalign" -f -p 4 "$build/unsigned.apk" "$build/aligned.apk"
KS=${DEV_KEYSTORE:-$PWD/.hotdogb-dev.keystore}
if [ ! -f "$KS" ]; then
  (umask 077; keytool -genkeypair -keystore "$KS" -storepass android -keypass android -alias fpv -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=hotdogb-offline-dev' >/dev/null 2>&1)
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android --out ../rx/out/hotdogbfpv-offline.apk "$build/aligned.apk"
"$BT/apksigner" verify --verbose ../rx/out/hotdogbfpv-offline.apk
badging=$("$BT/aapt2" dump badging ../rx/out/hotdogbfpv-offline.apk)
printf '%s\n' "$badging" | grep -E '^package:|^native-code:|^sdkVersion:|^targetSdkVersion:'
printf '%s\n' "$badging" | grep -F "versionCode='$code' versionName='$name'" >/dev/null
