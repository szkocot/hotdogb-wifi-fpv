"""Validate the precise host-side uninstaller ZIP and corresponding source files."""
import hashlib
import io
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]

def verify_uninstall_zip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        sources={'README.md':ROOT/'docs/UNINSTALL.md','LICENSE':ROOT/'LICENSE','uninstall.sh':ROOT/'tools/uninstall.sh'}
        expected=set(sources)|{'SHA256SUMS'}
        assert len(z.namelist())==len(expected) and set(z.namelist())==expected
        checksum=''.join(f'{hashlib.sha256(z.read(name)).hexdigest()}  {name}\n' for name in sorted(sources))
        assert z.read('SHA256SUMS').decode()==checksum
        for name,source in sources.items(): assert z.read(name)==source.read_bytes()
        assert (z.getinfo('uninstall.sh').external_attr>>16)&0o777==0o755

if __name__=='__main__':
    verify_uninstall_zip(Path(sys.argv[1]).read_bytes())
    print('Verified non-flashable host-side APK uninstaller ZIP and exact source/checksums.')
