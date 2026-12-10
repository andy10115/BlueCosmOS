#!/usr/bin/env python3
"""Resolve the same Common/Brew versions Aurora main selects, never Kinoite."""
import re
import sys
import yaml

URL = 'https://raw.githubusercontent.com/ublue-os/aurora/main/image-versions.yml'
EXPECTED = {'common': 'ghcr.io/get-aurora-dev/common', 'brew': 'ghcr.io/ublue-os/brew'}

def resolve(text):
    data = yaml.safe_load(text)
    rows = data['images']
    refs = []
    for name, repo in EXPECTED.items():
        found = [r for r in rows if r['name'] == name]
        if len(found) != 1:
            raise ValueError(f'Expected exactly one upstream {name}')
        r = found[0]
        if r['image'] != repo or not re.fullmatch(r'sha256:[a-f0-9]{64}', r['digest']):
            raise ValueError(f'Unexpected upstream repository/digest: {name}')
        # Digest alone is sufficient; no dependency on mutable tag semantics.
        refs.append(repo + '@' + r['digest'])
    return refs

if __name__ == '__main__':
    print('\n'.join(resolve(sys.stdin.read())))
