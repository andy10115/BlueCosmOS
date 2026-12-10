#!/usr/bin/env python3
"""Image and host trust configuration. Preserve unrelated container policies."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

REPO = re.compile(r'ghcr\.io/[a-z0-9]+(?:[-_.][a-z0-9]+)*/bluecosmos\Z')


def atomic_write(path: Path, content: str, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.bluecosmos-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def trust(root: Path, image: str, key: Path, required: bool):
    if not REPO.fullmatch(image):
        raise ValueError(f'Invalid image repository: {image}')
    if not key.is_file():
        if required:
            raise ValueError('cosign.pub missing. Generate and commit a real public key before publishing.')
        return False
    pub = key.read_text().strip() + '\n'
    if not re.fullmatch(r'-----BEGIN PUBLIC KEY-----\n[A-Za-z0-9+/=\n]+\n-----END PUBLIC KEY-----\n', pub):
        raise ValueError('Invalid PEM public key')
    subprocess.run(['openssl', 'pkey', '-pubin', '-noout'], input=pub, text=True, check=True, stdout=subprocess.DEVNULL)
    # In Fedora images /etc may be a build-time configuration tree. Do not
    # replace the default policy; extend only this exact repository.
    policy_path = root / 'etc/containers/policy.json'
    source = next((p for p in (policy_path, root / 'usr/etc/containers/policy.json', root / 'usr/share/containers/policy.json') if p.is_file()), None)
    if source is None:
        raise ValueError('No existing containers policy; refusing to invent a global default')
    policy = json.loads(source.read_text())
    if not isinstance(policy.get('default'), list):
        raise ValueError('Unexpected existing containers policy format')
    docker = policy.setdefault('transports', {}).setdefault('docker', {})
    key_path = '/etc/containers/keys/bluecosmos.pub'
    docker[image] = [{'type': 'sigstoreSigned', 'keyPath': key_path, 'signedIdentity': {'type': 'matchRepository'}}]
    if policy_path.exists() and not (policy_path.parent / 'policy.json.bluecosmos-backup').exists():
        shutil.copyfile(policy_path, policy_path.parent / 'policy.json.bluecosmos-backup')
    atomic_write(root / key_path.lstrip('/'), pub)
    # An exact repository scope avoids duplicating a registry-wide definition.
    atomic_write(root / 'etc/containers/registries.d/bluecosmos.yaml', f'docker:\n  {image}:\n    use-sigstore-attachments: true\n')
    atomic_write(policy_path, json.dumps(policy, indent=2) + '\n')
    return True


def configure(root: Path, image: str, key: Path, required: bool):
    trust(root, image, key, required)
    # Preserve Fedora ID, VERSION_ID, VARIANT_ID, vendor and CPE; changing
    # those can break RPM repository resolution and image-builder detection.
    p = root / 'usr/lib/os-release'
    data = p.read_text()
    for k, v in {'NAME': 'BlueCosmOS', 'PRETTY_NAME': 'BlueCosmOS (Fedora COSMIC Atomic)', 'LOGO': 'bluecosmos'}.items():
        if re.search(rf'(?m)^{k}=', data):
            data = re.sub(rf'(?m)^{k}=.*$', f'{k}="{v}"', data)
        else:
            data += f'\n{k}="{v}"\n'
    atomic_write(p, data.rstrip() + '\n')
    # Disable rpm-ostreed's built-in automatic staging, without disabling its
    # daemon (needed for legacy Fedora rebases and optional layering).
    p = root / 'etc/rpm-ostreed.conf'
    text = p.read_text() if p.exists() else '[Daemon]\n'
    text = re.sub(r'(?m)^[ \t]*#?[ \t]*AutomaticUpdatePolicy[ \t]*=.*\n?', '', text)
    if '[Daemon]' not in text:
        text = '[Daemon]\n' + text
    text = text.replace('[Daemon]', '[Daemon]\nAutomaticUpdatePolicy=none', 1)
    atomic_write(p, text)
    # The upstream default config is used as the base, retaining new options.
    p = root / 'usr/lib/uupd/config.json'
    cfg = json.loads(p.read_text())
    cfg.setdefault('modules', {}).setdefault('system', {})['notify-staged'] = True
    # Hardware checks remain enabled; firmware is not flashed automatically.
    atomic_write(p, json.dumps(cfg, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('/'))
    parser.add_argument('--image', required=True)
    parser.add_argument('--key', type=Path, required=True)
    parser.add_argument('--require-key', choices=['0', '1'], default='1')
    parser.add_argument('--trust-only', action='store_true')
    args = parser.parse_args()
    (trust if args.trust_only else configure)(args.root, args.image, args.key, args.require_key == '1')
