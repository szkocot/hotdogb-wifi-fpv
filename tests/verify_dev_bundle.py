"""Verify dev ZIP and its offline APK, including the native ABI and payload hashes."""
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import zipfile
from verify_uninstall_bundle import verify_uninstall_zip

path=Path(sys.argv[1]); expected={'hotdogbfpv-offline.apk','README.md','LICENSE','target.json','port-source.tar.gz','kepyur-source.tar.gz','manifest.json','hotdogb-fpv-uninstall.zip','SHA256SUMS'}
with zipfile.ZipFile(path) as z:
    assert len(z.namelist()) == len(expected) and set(z.namelist())==expected
    manifest=json.loads(z.read('manifest.json'))
    assert manifest['kind']=='offline-development-only' and manifest['flashable'] is False
    assert manifest['live_enabled'] is False and manifest['kernel_module'] is None and manifest['boot_image'] is None
    assert '-dev' in manifest['apk_version_name'] and 0 < manifest['apk_version_code'] <= 2100000000
    assert manifest['signing']=='ephemeral-dev-or-local-dev-key'
    assert set(manifest['files'])==expected-{'manifest.json','SHA256SUMS'}
    for name,digest in manifest['files'].items(): assert hashlib.sha256(z.read(name)).hexdigest()==digest
    checksums=''.join(f'{hashlib.sha256(z.read(name)).hexdigest()}  {name}\n' for name in sorted(expected-{'SHA256SUMS'}))
    assert z.read('SHA256SUMS').decode()==checksums
    verify_uninstall_zip(z.read('hotdogb-fpv-uninstall.zip'))
    target=json.loads(z.read('target.json')); assert target['device']=='hotdogb' and target['live_enabled'] is False
    with zipfile.ZipFile(io.BytesIO(z.read('hotdogbfpv-offline.apk'))) as apk:
        names=apk.namelist(); assert 'classes.dex' in names and 'AndroidManifest.xml' in names
        assert [p for p in names if p.startswith('lib/')]==['lib/arm64-v8a/libfpvrx_exec.so']
        assert not any(n.endswith(('.ko','boot.img','.mbn')) for n in names)
        elf=apk.read('lib/arm64-v8a/libfpvrx_exec.so')
        assert elf[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',elf,16)==(3,183)
        assert b'hotdogb live RF disabled' in elf and b'/dev/wcss' not in elf
        # All code runs in userspace; no inherited live capture symbols or root helper scripts.
        assert b'iw dev wlan0' not in elf and b'PHYDBG2AXI' not in elf
print('Verified offline-only package, corresponding source hashes, Android arm64 PIE, embedded APK-only uninstaller and checksums; no kernel/boot payload.')
