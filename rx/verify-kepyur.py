"""Verify exact decoder source contents, even from a distributed source archive."""
from pathlib import Path
import hashlib
import sys
root=Path(sys.argv[1]).resolve(); manifest=Path(__file__).with_name('kepyur-native.sha256')
expected={path:digest for digest,path in (line.rstrip('\n').split('  ',1) for line in manifest.read_text().splitlines())}
actual={}
for root_path in (root/'LICENSE',root/'native/dsp',root/'native/tests'):
    if root_path.is_symlink() or not root_path.exists(): raise SystemExit(f'unsafe/missing dependency: {root_path}')
    paths=[root_path] if root_path.is_file() else root_path.rglob('*')
    for path in paths:
        if path.is_symlink(): raise SystemExit(f'unexpected dependency symlink: {path}')
        if path.is_file(): actual[path.relative_to(root).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
if actual!=expected:
    raise SystemExit('kepyur source contents differ from pinned manifest: '+str(sorted(set(expected)^set(actual) | {k for k in expected.keys()&actual.keys() if expected[k]!=actual[k]})))
print(f'Verified {len(expected)} kepyur source file hashes')
