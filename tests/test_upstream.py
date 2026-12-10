import importlib.util
import json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def load(name, file):
    spec=importlib.util.spec_from_file_location(name,ROOT/file)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
up=load('up','ci/upstream.py')
recipes=load('recipes','build/import-aurora.py')
class UpstreamTests(unittest.TestCase):
    def manifest(self):
        return {'images':[{'name':'kinoite','image':'unused','digest':'sha256:'+'c'*64},{'name':'common','image':up.EXPECTED['common'],'tag':'latest','digest':'sha256:'+'a'*64},{'name':'brew','image':up.EXPECTED['brew'],'tag':'latest','digest':'sha256:'+'b'*64}]}
    def test_resolves_expected_repos_only(self):
        data=self.manifest();self.assertEqual(up.resolve(json.dumps(data)),[up.EXPECTED['common']+'@sha256:'+'a'*64,up.EXPECTED['brew']+'@sha256:'+'b'*64]);data['images'][1]['digest']='sha256:'+'d'*64;self.assertTrue(up.resolve(json.dumps(data))[0].endswith('d'*64))
    def test_rejects_wrong_repo_or_digest(self):
        for key,value in [('image','ghcr.io/evil/common'),('digest','latest'),('digest','sha256:aaa')]:
            data=self.manifest();data['images'][1][key]=value
            with self.assertRaises(ValueError):up.resolve(json.dumps(data))
    def test_missing_or_duplicate_manifest(self):
        for duplicate in [False,True]:
            data=self.manifest();row=data['images'].pop(1)
            if duplicate:data['images'] += [row,row]
            with self.assertRaises(ValueError):up.resolve(json.dumps(data))
    def test_new_recipe_and_changed_body_inherited(self):
        src={'apps.just':'# Install tool\n[group("Apps")]\ninstall-tool:\n    echo updated\n\nnew-tool:\n    echo new\n'}
        result,report=recipes.filter_sources(src,set(),set())
        self.assertIn('echo updated',result['apps.just']);self.assertIn('new-tool:',result['apps.just']);self.assertIn('[group("Apps")]',result['apps.just']);self.assertFalse(report)
    def test_exclusions_and_alias_chain(self):
        src={'system.just':'# no\n[group("System")]\ntoggle-devmode:\n    echo bad\n\ndevmode:\n    @ujust toggle-devmode\nalias x := devmode\n[group("System")]\nbenchmark:\n    echo good\n'}
        result,report=recipes.filter_sources(src,{'toggle-devmode'},set());self.assertEqual(set(report),{'toggle-devmode','devmode','x'});self.assertNotIn('echo bad',result['system.just']);self.assertIn('benchmark:',result['system.just'])
    def test_desktop_detection_and_collision(self):
        src={'system.just':'wallpaper:\n    qdbus-qt6 org.kde.plasmashell\n\nupdate:\n    echo upstream\n\n# KDE mention only\nnew-tool:\n    echo hello\n'}
        result,report=recipes.filter_sources(src,set(),{'update'});self.assertEqual(set(report),{'wallpaper','update'});self.assertIn('new-tool:',result['system.just'])
    def test_unsupported_syntax_and_duplicate_fail(self):
        for text in ['import "foo.just"\n','set shell := ["bash"]\n','a:\n    echo one\na:\n    echo two\n']:
            with self.assertRaises(ValueError):recipes.filter_sources({'apps.just':text},set(),set())
