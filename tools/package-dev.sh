#!/bin/bash
# Standalone offline APK + corresponding GPL source. This ZIP is never flashable.
set -euo pipefail
cd "$(dirname "$0")/.."
PIN=3c9f51de9e75b96e75b0ef01772fdecc4b49eb98
K=rx/third_party/kepyur
[ -z "$(git status --porcelain --untracked-files=normal)" ] || { echo 'Commit the exact source first; do not package a dirty checkout' >&2; exit 1; }
[ "$(git -C "$K" rev-parse HEAD)" = "$PIN" ] && [ -z "$(git -C "$K" status --porcelain --untracked-files=no)" ] || { echo 'Pinned clean kepyur checkout required' >&2; exit 1; }
# Rebuild from the exact clean sources. No phone or kernel operations.
bash rx/build.sh android-offline
bash app/build.sh
python3 tools/package-uninstall.py
python3 tests/verify_uninstall_bundle.py rx/out/hotdogb-fpv-uninstall.zip
stage=$(mktemp -d "${TMPDIR:-/tmp}/hotdogb-package.XXXXXX")
trap 'rm -rf "$stage"' EXIT
cp rx/out/hotdogbfpv-offline.apk rx/out/hotdogb-fpv-uninstall.zip "$stage/"
cp README.md LICENSE "$stage/"
cp targets/hotdogb-lineage-24.0-20261225.json "$stage/target.json"
git archive --format=tar --prefix=hotdogb-wifi-fpv/ HEAD | gzip -n > "$stage/port-source.tar.gz"
git -C "$K" archive --format=tar --prefix=kepyur/ "$PIN" | gzip -n > "$stage/kepyur-source.tar.gz"
python3 - "$stage" "$(git rev-parse HEAD)" "$PIN" "${APK_VERSION_NAME:-0.1-dev}" "${APK_VERSION_CODE:-1}" <<'PY'
from pathlib import Path
import hashlib, json, sys, zipfile
stage=Path(sys.argv[1]); files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()}
metadata={'schema':1,'kind':'offline-development-only','flashable':False,'live_enabled':False,'kernel_module':None,'boot_image':None,'commit':sys.argv[2],'kepyur_commit':sys.argv[3],'apk_version_name':sys.argv[4],'apk_version_code':int(sys.argv[5]),'signing':'ephemeral-dev-or-local-dev-key','files':files}
(stage/'manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
(stage/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in sorted(stage.iterdir())))
output=Path('rx/out/hotdogb-wifi-fpv-dev.zip')
with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for p in sorted(stage.iterdir()): z.write(p,p.name)
print(f'{output} sha256={hashlib.sha256(output.read_bytes()).hexdigest()}')
PY
python3 tests/verify_dev_bundle.py rx/out/hotdogb-wifi-fpv-dev.zip
