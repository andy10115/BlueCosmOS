import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
REPO='ghcr.io/example/bluecosmos'
def load(name, path):
    spec=importlib.util.spec_from_file_location(name, ROOT/path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
configure=load('configure','build/configure.py')


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.key=self.root/'cosign.pub'
        priv=self.root/'private.key'
        subprocess.run(['openssl','genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:P-256','-out',str(priv)],check=True,capture_output=True)
        subprocess.run(['openssl','pkey','-in',str(priv),'-pubout','-out',str(self.key)],check=True,capture_output=True)
        self.original={'default':[{'type':'insecureAcceptAnything'}],'transports':{'docker':{'example.org/other':[{'type':'reject'}]},'dir':{'':[{'type':'reject'}]}}}
        self.write('etc/containers/policy.json',json.dumps(self.original))
        self.write('usr/lib/os-release','NAME="Fedora Linux"\nID=fedora\nVERSION_ID=45\nVARIANT_ID=cosmic-atomic\n')
        self.write('etc/rpm-ostreed.conf','[Daemon]\n#AutomaticUpdatePolicy=stage\nIdleExitTimeout=60\n')
    def write(self, name, content):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
    def read(self,name): return (self.root/name).read_text()
    def test_preserves_policy_and_os_identity(self):
        configure.configure(self.root,REPO,self.key,True)
        p=json.loads(self.read('etc/containers/policy.json'))
        self.assertEqual(p['default'], self.original['default'])
        self.assertEqual(p['transports']['dir'],self.original['transports']['dir'])
        self.assertEqual(p['transports']['docker']['example.org/other'],[{'type':'reject'}])
        self.assertEqual(p['transports']['docker'][REPO][0]['type'],'sigstoreSigned')
        self.assertIn(REPO,self.read('etc/containers/registries.d/bluecosmos.yaml'))
        self.assertEqual(json.loads(self.read('etc/containers/policy.json.bluecosmos-backup')),self.original)
        osr=self.read('usr/lib/os-release')
        for s in ['ID=fedora','VERSION_ID=45','VARIANT_ID=cosmic-atomic','NAME="BlueCosmOS"']: self.assertIn(s,osr)
        self.assertIn('IdleExitTimeout=60',self.read('etc/rpm-ostreed.conf'))
        self.assertIn('AutomaticUpdatePolicy=none',self.read('etc/rpm-ostreed.conf'))
    def test_idempotent(self):
        configure.configure(self.root,REPO,self.key,True)
        paths=['etc/containers/policy.json','usr/lib/os-release','etc/rpm-ostreed.conf']
        before=[self.read(p) for p in paths]
        configure.configure(self.root,REPO,self.key,True)
        self.assertEqual(before,[self.read(p) for p in paths])
    def test_uupd_no_config_uses_upstream_defaults(self):
        configure.configure(self.root, REPO, self.key, True)
        for path in ('etc/uupd/config.json', 'usr/lib/uupd/config.json'):
            self.assertFalse((self.root / path).exists())

    def test_uupd_preserves_package_and_user_config(self):
        # Model the actual upstream configuration schema and both supported paths.
        package_config = '{"modules":{"system":{"disable":false},"flatpak":{"disable":false}}}\n'
        user_config = '{"modules":{"brew":{"disable":true}}}\n'
        for layout in ('etc-only', 'usr-only', 'both'):
            with self.subTest(layout=layout):
                etc = self.root / 'etc/uupd/config.json'
                usr = self.root / 'usr/lib/uupd/config.json'
                for path in (etc, usr):
                    path.unlink(missing_ok=True)
                if layout in ('etc-only', 'both'):
                    self.write('etc/uupd/config.json', user_config)
                if layout in ('usr-only', 'both'):
                    self.write('usr/lib/uupd/config.json', package_config)
                before = {p: p.read_bytes() if p.exists() else None for p in (etc, usr)}
                configure.configure(self.root, REPO, self.key, True)
                self.assertEqual(before, {p: p.read_bytes() if p.exists() else None for p in (etc, usr)})

    def test_missing_optional_key(self):
        self.key.unlink(); self.assertFalse(configure.trust(self.root,REPO,self.key,False))
        self.assertEqual(json.loads(self.read('etc/containers/policy.json')),self.original)
        with self.assertRaises(ValueError): configure.trust(self.root,REPO,self.key,True)
    def test_bad_key_and_scope(self):
        with self.assertRaises(ValueError): configure.trust(self.root,'ghcr.io/example/*',self.key,True)
        self.key.write_text('-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n')
        with self.assertRaises(subprocess.CalledProcessError): configure.trust(self.root,REPO,self.key,True)
        self.assertEqual(json.loads(self.read('etc/containers/policy.json')),self.original)
    def test_no_policy_fails_closed(self):
        (self.root/'etc/containers/policy.json').unlink()
        with self.assertRaises(ValueError): configure.trust(self.root,REPO,self.key,True)
    def test_malformed_policy_fails_closed(self):
        self.write('etc/containers/policy.json','{}')
        with self.assertRaises(ValueError): configure.trust(self.root,REPO,self.key,True)
        self.assertEqual(self.read('etc/containers/policy.json'),'{}')
