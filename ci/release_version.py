#!/usr/bin/env python3
"""Map a strictly validated dev prerelease tag to Android version fields."""
import re
import sys


def parse_tag(tag):
    match = re.fullmatch(r'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-dev\.([1-9][0-9]*)', tag)
    if match is None:
        raise ValueError('only vMAJOR.MINOR.PATCH-dev.N tags are accepted')
    major, minor, patch, dev = map(int, match.groups())
    if major > 20 or minor > 99 or patch > 99 or dev > 9999:
        raise ValueError('tag outside Android versionCode bounds')
    return tag[1:], major * 100000000 + minor * 1000000 + patch * 10000 + dev


if __name__ == '__main__':
    try:
        name, code = parse_tag(sys.argv[1])
    except (ValueError, IndexError) as error:
        print(f'dev release tag rejected: {error}', file=sys.stderr)
        sys.exit(1)
    print(f'APK_VERSION_NAME={name}\nAPK_VERSION_CODE={code}')
