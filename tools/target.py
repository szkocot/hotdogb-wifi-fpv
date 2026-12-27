#!/usr/bin/env python3
"""Validate pinned, public LineageOS artifacts offline. No adb, root or RF I/O."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'targets/hotdogb-lineage-24.0-20261225.json'


def load_profile():
    p = json.loads(PROFILE.read_text())
    if p.get('device') != 'hotdogb' or p.get('live_enabled') is not False or p.get('verified_rf_profile') is not None:
        raise ValueError('unsupported or unexpected target profile; live access remains blocked')
    return p


def checked_file(path, spec):
    path = Path(path)
    if not path.is_file() or path.stat().st_size != spec['size']:
        raise ValueError(f'{path.name}: size does not match pinned artifact')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != spec['sha256']:
        raise ValueError(f'{path.name}: SHA-256 does not match pinned artifact')
    return data


def verify_manifest(path, profile):
    data = checked_file(path, profile['manifest'])
    root = ET.fromstring(data)
    for name, revision in profile['sources'].items():
        matches = [p for p in root.iter('project') if p.get('name') == name]
        if len(matches) != 1 or matches[0].get('revision') != revision:
            raise ValueError(f'build-manifest source mismatch: {name}')
    return dict(profile['sources'])


def verify_boot(path, profile):
    spec = profile['boot']
    blob = checked_file(path, spec)
    if blob[:8] != b'ANDROID!' or len(blob) < 44:
        raise ValueError('unsupported Android boot header')
    kernel_size = struct.unpack_from('<I', blob, 8)[0]
    page_size, header = struct.unpack_from('<II', blob, 36)
    if (header, kernel_size, page_size) != (spec['header_version'], spec['kernel_size'], spec['page_size']):
        raise ValueError('boot header fields differ from pinned image')
    if page_size + kernel_size > len(blob):
        raise ValueError('truncated kernel image')
    kernel = blob[page_size:page_size + kernel_size]
    if hashlib.sha256(kernel).hexdigest() != spec['kernel_sha256']:
        raise ValueError('kernel image SHA-256 mismatch')
    if profile['vermagic'].encode() + b'\x00' not in kernel:
        raise ValueError('expected kernel vermagic not found')
    start = kernel.find(b'IKCFG_ST')
    end = kernel.find(b'IKCFG_ED', start + 8)
    if start < 0 or end < 0:
        raise ValueError('embedded IKCONFIG absent')
    config = gzip.decompress(kernel[start + 8:end])
    if hashlib.sha256(config).hexdigest() != spec['config_sha256']:
        raise ValueError('embedded kernel config SHA-256 mismatch')
    values = {}
    for line in config.decode('utf-8').splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            k, v = line.split('=', 1)
            values[k] = v
        elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
            values[line[2:-11]] = 'n'
    for k, expected in profile['kernel_config'].items():
        if values.get(k) != expected:
            raise ValueError(f'kernel configuration mismatch: {k}')
    return {k: values[k] for k in profile['kernel_config']}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest='command', required=True)
    commands.add_parser('status')
    verify = commands.add_parser('verify', help='check the official build manifest and boot.img (files only)')
    verify.add_argument('--manifest', required=True)
    verify.add_argument('--boot', required=True)
    commands.add_parser('require-live', help='refuses until an actual radio/firmware profile is verified')
    args = ap.parse_args()
    try:
        p = load_profile()
        if args.command == 'require-live':
            print('BLOCKED: no verified hotdogb firmware, RF mapping or module ABI; no device access.', file=sys.stderr)
            return 78
        if args.command == 'status':
            print(json.dumps({k: p[k] for k in ('device', 'lineage_version', 'build_date', 'kernel_release', 'live_enabled')}, indent=2))
        else:
            sources = verify_manifest(args.manifest, p)
            config = verify_boot(args.boot, p)
            print(json.dumps({'device': p['device'], 'build': p['build'], 'official_artifacts_verified': True,
                              'kernel_release': p['kernel_release'], 'vermagic': p['vermagic'],
                              'sources': sources, 'kernel_config': config, 'live_enabled': False}, indent=2))
        return 0
    except (OSError, ValueError, ET.ParseError, EOFError) as error:
        print(f'target verification failed: {error}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
