import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import tomllib
import yaml

ROOT = Path(__file__).resolve().parents[1]

def workflow(name):
    return yaml.load((ROOT / '.github/workflows' / name).read_text(), Loader=yaml.BaseLoader)

class StaticTests(unittest.TestCase):
    def test_shell_syntax(self):
        for p in [*ROOT.glob('build/*.sh'), *ROOT.glob('ci/*.sh')]:
            with self.subTest(path=p):
                subprocess.run(['bash', '-n', str(p)], check=True)
        for p in ROOT.glob('.github/workflows/*.yml'):
            for job in workflow(p.name)['jobs'].values():
                for step in job['steps']:
                    if 'run' in step:
                        subprocess.run(['bash','-n'], input=step['run'], text=True, check=True)

    def test_pinned_actions(self):
        for p in ROOT.glob('.github/workflows/*.yml'):
            w = workflow(p.name)
            self.assertIn('on', w)
            for job in w['jobs'].values():
                for step in job['steps']:
                    if 'uses' in step:
                        self.assertRegex(step['uses'], r'@\w{40}$')

    def test_pr_permissions_and_signing(self):
        w = workflow('build.yml')
        self.assertEqual(w['permissions'], {'contents':'read'})
        pr = w['jobs']['pr-build']
        self.assertEqual(pr['permissions'], {'contents':'read'})
        self.assertNotIn('secrets.', str(pr))
        self.assertNotIn('publish.sh', str(pr))
        self.assertIn('refs/heads/main', w['jobs']['build']['if'])
        self.assertEqual(w['jobs']['build']['needs'], 'validate')
        self.assertIn('ci/build-image.sh', str(w['jobs']['build']))
        self.assertIn('ci/publish.sh', str(w['jobs']['build']))
        self.assertIn('inputs.tested', workflow('promote.yml')['jobs']['promote']['if'])
        self.assertNotIn('packages: write', (ROOT/'.github/workflows/installer.yml').read_text())

    def test_registry_serialization(self):
        for name in ['promote.yml','installer.yml']:
            w = workflow(name)
            self.assertEqual(w['concurrency']['group'],'bluecosmos-registry')
            self.assertEqual(w['concurrency']['cancel-in-progress'],'false')
        self.assertIn('bluecosmos-registry', workflow('build.yml')['concurrency']['group'])

    def test_base_and_payloads(self):
        c = (ROOT/'Containerfile').read_text()
        self.assertIn('quay.io/fedora-ostree-desktops/cosmic-atomic:45', c)
        self.assertNotRegex(c,r'@sha256:[0-9a-f]{64}')
        self.assertIn('ci/upstream.py',(ROOT/'ci/build-image.sh').read_text())
        self.assertIn('from=ctx,source=/,target=/ctx', c)
        self.assertIn('RUN bootc container lint', c)
        self.assertIn('quay.io/fedora-ostree-desktops/cosmic-atomic:45',(ROOT/'ci/build-image.sh').read_text())
        self.assertNotIn('aurora:stable',c)

    def test_configs(self):
        with (ROOT/'config/iso.toml').open('rb') as f:
            self.assertEqual(tomllib.load(f)['customizations']['iso']['volume_id'],'BLUECOSMOS')
        self.assertTrue(ET.parse(ROOT/'assets/mark.svg').getroot().tag.endswith('svg'))
        pkgs = [x for x in (ROOT/'config/packages.txt').read_text().splitlines() if x and not x.startswith('#')]
        self.assertEqual(len(pkgs),len(set(pkgs)))
        for pkg in pkgs: self.assertRegex(pkg,r'^[a-zA-Z0-9_.+-]+$')
        for name in ['.containerignore','.gitignore']:
            self.assertIn('*.key',(ROOT/name).read_text())
        self.assertNotIn('cosign.pub',(ROOT/'.containerignore').read_text())
