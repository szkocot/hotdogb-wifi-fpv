#!/bin/sh
# Optional host-side uninstaller for this OFFLINE DEV APK only. Not a recovery/boot script.
set -eu
PKG=com.hotdogb.fpv
usage() {
  printf '%s\n' 'Usage: sh uninstall.sh --serial SERIAL' \
    'Select your own hotdogb phone explicitly (adb devices -l).' \
    'This only uninstalls com.hotdogb.fpv and requires typed confirmation. No root/flash/boot changes.'
}
fail() { printf '%s\n' "$*" >&2; exit 1; }
if [ "${1:-}" = --help ] || [ "${1:-}" = -h ]; then usage; exit 0; fi
[ "$#" -eq 2 ] && [ "$1" = --serial ] || { usage >&2; exit 2; }
serial="$2"
case "$serial" in ''|-*|*[!A-Za-z0-9._:-]*) fail 'Invalid or missing ADB serial.';; esac
[ "${#serial}" -le 128 ] || fail 'ADB serial is too long.'
command -v adb >/dev/null 2>&1 || fail 'ADB not installed; use Android Settings → Apps → Hotdogb FPV (offline) → Uninstall instead.'

on_device() { adb -s "$serial" "$@"; }
prop() {
  value=$(on_device shell getprop "$1") || fail 'Cannot read device identity.'
  printf '%s' "$value" | tr -d '\r'
}
check_device() {
  state=$(on_device get-state) || fail 'Selected ADB device unavailable.'
  [ "$(printf '%s' "$state" | tr -d '\r')" = device ] || fail 'Selected ADB device not in normal authorized Android mode.'
  lineage=$(prop ro.lineage.device) || fail 'Cannot read LineageOS device identity.'
  product=$(prop ro.product.device) || fail 'Cannot read product identity.'
  system=$(prop ro.product.system.device) || fail 'Cannot read system identity.'
  if [ -n "$lineage" ]; then
    [ "$lineage" = hotdogb ] || fail 'Refusing: device is not hotdogb (OnePlus 7T).'
  else
    [ "$product" = hotdogb ] || [ "$system" = hotdogb ] || fail 'Refusing: hotdogb device identity not confirmed.'
  fi
}
package_present() {
  list=$(on_device shell pm list packages "$PKG") || fail 'Unable to query package manager; no further changes attempted.'
  list=$(printf '%s' "$list" | tr -d '\r')
  if [ -n "$list" ] && printf '%s\n' "$list" | grep -Evq '^package:[A-Za-z0-9_.]+$'; then
    fail 'Unexpected package manager output; refusing to proceed.'
  fi
  printf '%s\n' "$list" | grep -Fxq "package:$PKG"
}

check_device
if ! package_present; then
  printf '%s\n' "$PKG is not installed on the selected hotdogb; no action taken."
  exit 0
fi
printf '\n%s\n' "Selected hotdogb serial: $serial" "Package: $PKG" \
  'WARNING: uninstalling removes this package and its private app data/cache from the selected phone (all Android users).' \
  'Export captures or recordings you want to keep first. No command will delete shared Movies/HotdogbFPV files.' \
  'No kernel, firmware, other apps, or Wi-Fi settings will be touched.'
printf '\nType UNINSTALL %s to proceed (anything else cancels): ' "$PKG"
IFS= read -r answer || { printf '\n%s\n' 'Cancelled; nothing uninstalled.'; exit 2; }
[ "$answer" = "UNINSTALL $PKG" ] || { printf '%s\n' 'Cancelled; nothing uninstalled.'; exit 2; }
# Recheck chosen device and exact package immediately before mutation.
check_device
if ! package_present; then
  printf '%s\n' "$PKG is not installed on the selected hotdogb; no action taken."
  exit 0
fi
if ! uninstall_result=$(on_device uninstall "$PKG"); then
  printf '%s\n' "$uninstall_result" >&2
  fail 'ADB uninstall failed; no further changes attempted.'
fi
if package_present; then fail 'Package manager still reports this app installed; no further changes attempted.'; fi
printf '%s\n' "Uninstalled $PKG from the selected hotdogb. No other package was selected."
