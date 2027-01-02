"""Run actual publisher against isolated local Git and synthetic gh CLI only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
MOCK=r'''#!/usr/bin/env python3
import sys,os,json,pathlib,hashlib
args=sys.argv[1:]
root=pathlib.Path(os.environ['FIXTURE'])
p=root/'state.json'
state=json.loads(p.read_text())
fault=os.environ.get('FAULT','')
def save():p.write_text(json.dumps(state))
def out(value):print(json.dumps(value) if not isinstance(value,str) else value)
def fail():sys.exit(2)
def log(name):
    state['writes'].append(name);save()
if args[0]=='release':
    assert args[:3]==['release','create',state['tag']] and '--draft' in args and '--verify-tag' in args
    assert args[args.index('--target')+1]==state['sha']
    asset=state['asset'];body=pathlib.Path(args[args.index('--notes-file')+1]).read_text()
    assert asset['name'] in args
    state['release']={'id':77,'name':'Terminal Reader '+state['tag'],'tag_name':state['tag'],'target_commitish':state['sha'],'draft':True,'prerelease':False,'body':body,'assets':[asset]}
    log('draft');sys.exit(0)
assert args[0]=='api'
method=args[args.index('--method')+1] if '--method' in args else 'GET'
path=next(x for x in args if x.startswith('repos/'))
if method=='POST':
    assert state['release'] is None and state['tag_sha'] is None
    assert 'ref=refs/tags/'+state['tag'] in args and 'sha='+state['sha'] in args
    state['tag_sha']=state['sha'];log('tag')
elif method=='PATCH':
    assert path.endswith('/releases/77') and state['release']['draft'] and 'draft=false' in args
    state['release']['draft']=False;log('publish')
elif '/git/ref/heads/main' in path:
    out(state['sha'])
    if fault=='main':fail()
elif '/git/ref/tags/' in path or '/commits/' in path:
    out(state['tag_sha'])
    if fault=='tag':fail()
elif '/releases?per_page=' in path:
    out([] if state['release'] is None else [state['release']])
    if fault=='list':fail()
elif '/releases/assets/' in path:
    assert path.endswith('/assets/99')
    b=(root/'asset.zip').read_bytes()
    sys.stdout.buffer.write(b+(b'x' if fault=='bytes' else b''))
    if fault=='asset-exit':fail()
elif '/releases/77' in path:
    r=json.loads(json.dumps(state['release']))
    if fault=='body':r['body']+='\n'
    if fault=='asset-id':r['assets'][0]['id']=100
    if fault=='digest':r['assets'][0]['digest']='sha256:'+'0'*64
    if fault=='wrong-id':r['id']=78
    out(r)
    if fault=='metadata':fail()
else:fail()
'''
class Publisher(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.repo=self.base/'repo';self.repo.mkdir()
        for name in ['scripts','icons','vendor']:
            shutil.copytree(ROOT/name,self.repo/name,ignore=shutil.ignore_patterns('__pycache__'))
        for name in ['manifest.json','package.json','package-lock.json','background.js','extract.js','reader.css','reader.html','reader.js','sanitize.js','search.js','changelog.html','changelog.json','CHANGELOG.md','LICENSE','NOTICE.md','PRIVACY.md']:
            shutil.copyfile(ROOT/name,self.repo/name)
        self.env={'PATH':str(self.base)+':'+os.environ['PATH'],'HOME':str(self.base),'FIXTURE':str(self.base),'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_AUTHOR_NAME':'Fixture','GIT_AUTHOR_EMAIL':'fixture@example.invalid','GIT_COMMITTER_NAME':'Fixture','GIT_COMMITTER_EMAIL':'fixture@example.invalid','GITHUB_REPOSITORY':'fixture/example','GITHUB_REPOSITORY_ID':'1451799068','GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'push'}
        self.run_cmd(['git','init','-q'])
        self.run_cmd(['git','add','.']);self.run_cmd(['git','commit','-qm','fixture'])
        self.sha=self.run_cmd(['git','rev-parse','HEAD']).stdout.decode().strip();self.env['GITHUB_SHA']=self.sha
        # Local bare origin only, no network.
        self.run_cmd(['git','init','-q','--bare',str(self.base/'origin.git')]);self.run_cmd(['git','remote','add','origin',str(self.base/'origin.git')])
        name=self.run_cmd(['python3','-B','scripts/package.py']).stdout.decode().strip()
        data=(self.repo/name).read_bytes();(self.base/'asset.zip').write_bytes(data)
        v=json.loads((self.repo/'manifest.json').read_text())['version']
        self.state={'sha':self.sha,'tag':'v'+v,'tag_sha':None,'release':None,'writes':[],'asset':{'name':name,'size':len(data),'digest':'sha256:'+hashlib.sha256(data).hexdigest(),'state':'uploaded','id':99}}
        self.save()
        gh=self.base/'gh';gh.write_text(MOCK);gh.chmod(0o700)
    def save(self):(self.base/'state.json').write_text(json.dumps(self.state))
    def load(self):return json.loads((self.base/'state.json').read_text())
    def run_cmd(self,args,check=True,env=None):
        return subprocess.run(args,cwd=self.repo,env=env or self.env,check=check,capture_output=True,timeout=20)
    def invoke(self,check=False,fault='',event='push'):
        e=dict(self.env,FAULT=fault,GITHUB_EVENT_NAME=event)
        return self.run_cmd(['bash','scripts/release.sh']+(['--check-only'] if check else []),False,e)
    def ok(self,r):self.assertEqual(r.returncode,0,r.stdout.decode()+r.stderr.decode())
    def test_create_noop(self):
        self.ok(self.invoke(True));self.assertEqual(self.load()['writes'],[])
        self.ok(self.invoke());self.assertEqual(self.load()['writes'],['tag','draft','publish'])
        self.ok(self.invoke());self.assertEqual(self.load()['writes'],['tag','draft','publish'])
    def test_readonly_and_errors(self):
        for fault in ['list','main']:
            self.assertNotEqual(self.invoke(fault=fault).returncode,0)
            self.assertEqual(self.load()['writes'],[])
        self.assertNotEqual(self.invoke(event='pull_request').returncode,0)
        self.assertEqual(self.load()['writes'],[])
    def test_draft_recovery_and_integrity(self):
        self.assertNotEqual(self.invoke(fault='body').returncode,0)
        self.assertEqual(self.load()['writes'],['tag','draft'])
        for fault in ['asset-id','digest','wrong-id','bytes','asset-exit','metadata','tag']:
            with self.subTest(fault=fault):
                self.assertNotEqual(self.invoke(fault=fault).returncode,0)
                self.assertEqual(self.load()['writes'],['tag','draft'])
        self.ok(self.invoke(True));self.assertEqual(self.load()['writes'],['tag','draft'])
        self.ok(self.invoke());self.assertEqual(self.load()['writes'],['tag','draft','publish'])
    def test_orphan_tag(self):
        self.run_cmd(['git','tag',self.state['tag']]);self.run_cmd(['git','push','origin',self.state['tag']])
        self.assertNotEqual(self.invoke(True).returncode,0);self.assertEqual(self.load()['writes'],[])
if __name__=='__main__':unittest.main()
