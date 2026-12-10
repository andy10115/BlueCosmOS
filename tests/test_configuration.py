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
        self.write('usr/lib/uupd/config.json',json.dumps({'modules':{'system':{'enabled':True},'flatpak':{'enabled':True}},'unknown':1}))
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
        cfg=json.loads(self.read('usr/lib/uupd/config.json'));self.assertEqual(cfg['unknown'],1);self.assertTrue(cfg['modules']['flatpak']['enabled']);self.assertTrue(cfg['modules']['system']['notify-staged'])
    def test_idempotent(self):
        configure.configure(self.root,REPO,self.key,True)
        paths=['etc/containers/policy.json','usr/lib/os-release','etc/rpm-ostreed.conf','usr/lib/uupd/config.json']
        before=[self.read(p) for p in paths]
        configure.configure(self.root,REPO,self.key,True)
        self.assertEqual(before,[self.read(p) for p in paths])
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
