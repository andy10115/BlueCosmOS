"""Simulate CLI contracts. No containers or remote registry are contacted."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
DIGEST='sha256:'+'a'*64
OLD='sha256:'+'b'*64
BASE='sha256:'+'c'*64
REPO='ghcr.io/example/bluecosmos'
MOCK='''#!/usr/bin/env python3
import os, sys, json
from pathlib import Path
name=Path(sys.argv[0]).name; args=sys.argv[1:]; env=os.environ
p=Path(env['MOCK_STATE']); s=json.loads(p.read_text())
with open(env['MOCK_LOG'],'a') as f: f.write(json.dumps([name,*args])+'\\n')
def save(): p.write_text(json.dumps(s))
def fail(flag):
    if env.get(flag)=='1': sys.exit(1)
if name=='curl':
    fail('FAIL_MANIFEST')
    print(json.dumps({'images':[{'name':'common','image':'ghcr.io/get-aurora-dev/common','digest':env.get('MOCK_COMMON','sha256:'+'d'*64)},{'name':'brew','image':'ghcr.io/ublue-os/brew','digest':'sha256:'+'e'*64}]})); sys.exit(0)
if name=='sudo': os.execvp(args[0],args)
if name=='podman':
    if args[0]=='build': fail('FAIL_BUILD')
    elif args[0]=='run': fail('FAIL_SMOKE')
    elif args[0]=='push':
        fail('FAIL_PUSH'); target=args[-1].removeprefix('docker://');s['tags'][target]=env['MOCK_DIGEST'];save()
        Path(args[args.index('--digestfile')+1]).write_text(env['MOCK_DIGEST'])
    elif args[:2]==['image','inspect']: print('test-image-id')
    else: sys.exit(2)
elif name=='cosign':
    if args[0]=='public-key': print(Path(env['MOCK_PUB']).read_text())
    elif args[0]=='sign':
        fail('FAIL_SIGN');s['signed'].append(args[-1].split('@')[-1]);save()
    elif args[0]=='verify':
        fail('FAIL_VERIFY');sys.exit(0 if args[-1].split('@')[-1] in s['signed'] else 1)
    else: sys.exit(2)
elif name=='skopeo':
    if args[0]=='inspect':
        target=args[-1].removeprefix('docker://')
        if target.startswith('quay.io/'): print(env['MOCK_BASE'])
        elif target in s['tags']: print(s['tags'][target])
        else: sys.exit(1)
    elif args[0]=='copy':
        fail('FAIL_COPY'); digest=args[-2].split('@')[-1];target=args[-1].removeprefix('docker://')
        s['tags'][target]=env['MOCK_OLD'] if env.get('MISMATCH_COPY')=='1' else digest;save()
    else: sys.exit(2)
else: sys.exit(2)
'''

class CITests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.d=Path(temp.name)
        (self.d/'bin').mkdir(); script=self.d/'bin'/'mock';script.write_text(MOCK);script.chmod(0o755)
        for n in ['sudo','podman','cosign','skopeo','curl']: (self.d/'bin'/n).symlink_to(script)
        (self.d/'ci').symlink_to(ROOT/'ci');(self.d/'Containerfile').symlink_to(ROOT/'Containerfile')
        self.key=self.d/'cosign.pub';self.new_key(self.key)
        self.state=self.d/'state.json';self.state.write_text(json.dumps({'tags':{REPO+':testing':OLD,REPO+':stable':OLD},'signed':[OLD]}))
        self.log=self.d/'log';self.log.touch()
        self.env={**os.environ,'PATH':str(self.d/'bin')+':'+os.environ['PATH'],'MOCK_STATE':str(self.state),'MOCK_LOG':str(self.log),'MOCK_PUB':str(self.key),'MOCK_DIGEST':DIGEST,'MOCK_OLD':OLD,'MOCK_BASE':BASE,'IMAGE_REPO':REPO,'LOCAL_IMAGE':'localhost/bluecosmos:ci','GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'2','COSIGN_PRIVATE_KEY':'mock-only','GITHUB_OUTPUT':str(self.d/'output'),'GITHUB_STEP_SUMMARY':str(self.d/'summary'),'PROMOTE_DIGEST':DIGEST}
    def new_key(self,path):
        private=path.with_suffix('.key');subprocess.run(['openssl','genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:P-256','-out',str(private)],check=True,capture_output=True);subprocess.run(['openssl','pkey','-in',str(private),'-pubout','-out',str(path)],check=True,capture_output=True)
    def run_script(self,name,success=True,**kwargs):
        p=subprocess.run(['bash',str(ROOT/'ci'/name)],cwd=self.d,env={**self.env,**kwargs},capture_output=True,text=True)
        self.assertEqual(p.returncode==0,success,msg=p.stdout+p.stderr);return p
    def tags(self): return json.loads(self.state.read_text())['tags']
    def calls(self): return [json.loads(x) for x in self.log.read_text().splitlines()]
    def test_build_passes_digest_and_runs_smoke(self):
        self.run_script('build-image.sh');calls=self.calls();build=next(c for c in calls if c[:2]==['podman','build'])
        self.assertIn('BASE_IMAGE=quay.io/fedora-ostree-desktops/cosmic-atomic:45@'+BASE,build)
        self.assertIn('AURORA_COMMON=ghcr.io/get-aurora-dev/common@sha256:'+'d'*64,build)
        self.assertIn('BREW_IMAGE=ghcr.io/ublue-os/brew@sha256:'+'e'*64,build)
        self.assertTrue(any(c[:2]==['podman','run'] for c in calls))
    def test_new_upstream_digest_inherited(self):
        self.run_script('build-image.sh',MOCK_COMMON='sha256:'+'f'*64)
        build=next(c for c in self.calls() if c[:2]==['podman','build'])
        self.assertIn('AURORA_COMMON=ghcr.io/get-aurora-dev/common@sha256:'+'f'*64,build)
    def test_manifest_failure_stops_build(self):
        self.run_script('build-image.sh',False,FAIL_MANIFEST='1')
        self.assertFalse(any(c[:2]==['podman','build'] for c in self.calls()))
    def test_invalid_manifest_stops_build(self):
        self.run_script('build-image.sh',False,MOCK_COMMON='latest')
        self.assertFalse(any(c[:2]==['podman','build'] for c in self.calls()))
    def test_build_failure_stops(self):
        self.run_script('build-image.sh',False,FAIL_BUILD='1');self.assertFalse(any(c[:2]==['podman','run'] for c in self.calls()))
    def test_smoke_failure_stops(self):
        self.run_script('build-image.sh',False,FAIL_SMOKE='1');self.assertFalse(any(c[:3]==['podman','image','inspect'] for c in self.calls()))
    def test_publish_then_promote_exact_digest(self):
        self.run_script('publish.sh');tags=self.tags();self.assertEqual(tags[REPO+':build-123-2'],DIGEST);self.assertEqual(tags[REPO+':testing'],DIGEST);self.assertEqual(tags[REPO+':stable'],OLD)
        self.assertIn(DIGEST,(self.d/'output').read_text());self.run_script('promote.sh');self.assertEqual(self.tags()[REPO+':stable'],DIGEST)
        self.assertFalse(any(c[:2]==['podman','build'] for c in self.calls()))
    def test_sign_failure_preserves_channels(self):
        self.run_script('publish.sh',False,FAIL_SIGN='1');self.assertEqual(self.tags()[REPO+':testing'],OLD);self.assertEqual(self.tags()[REPO+':stable'],OLD)
    def test_verify_failure_preserves_channels(self):
        self.run_script('publish.sh',False,FAIL_VERIFY='1');self.assertEqual(self.tags()[REPO+':testing'],OLD)
    def test_push_failure_preserves_channels(self):
        self.run_script('publish.sh',False,FAIL_PUSH='1');self.assertEqual(self.tags()[REPO+':testing'],OLD)
    def test_copy_failure_preserves_channels(self):
        self.run_script('publish.sh',False,FAIL_COPY='1');self.assertEqual(self.tags()[REPO+':testing'],OLD)
    def test_mismatched_copy_detected(self):
        self.run_script('publish.sh',False,MISMATCH_COPY='1');self.assertFalse((self.d/'output').exists())
    def test_wrong_key_stops_before_push(self):
        other=self.d/'other.pub';self.new_key(other);self.run_script('publish.sh',False,MOCK_PUB=str(other));self.assertFalse(any(c[:2]==['podman','push'] for c in self.calls()))
    def test_unsigned_promotion_rejected(self):
        self.run_script('promote.sh',False);self.assertEqual(self.tags()[REPO+':stable'],OLD)
    def test_bad_digest_and_repo(self):
        self.run_script('promote.sh',False,PROMOTE_DIGEST='latest');self.run_script('build-image.sh',False,IMAGE_REPO='ghcr.io/example/evil');self.assertEqual(self.calls(),[])
