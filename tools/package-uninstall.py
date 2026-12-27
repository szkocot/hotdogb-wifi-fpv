#!/usr/bin/env python3
"""Make a separate deterministic non-flashable DEV APK uninstaller ZIP."""
import hashlib
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
output=ROOT/'rx/out/hotdogb-fpv-uninstall.zip'
output.parent.mkdir(parents=True,exist_ok=True)
files={'README.md':(ROOT/'docs/UNINSTALL.md').read_bytes(),
       'LICENSE':(ROOT/'LICENSE').read_bytes(),
       'uninstall.sh':(ROOT/'tools/uninstall.sh').read_bytes()}
files['SHA256SUMS']=''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name,data in sorted(files.items())).encode()
with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(files.items()):
        entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
        entry.create_system=3;entry.external_attr=(0o100755 if name=='uninstall.sh' else 0o100644)<<16
        entry.compress_type=zipfile.ZIP_DEFLATED
        z.writestr(entry,data)
print(f'{output} sha256={hashlib.sha256(output.read_bytes()).hexdigest()}')
