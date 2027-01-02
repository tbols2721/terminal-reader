"""Synthetic canonical history, metadata and ZIP corruption tests; no network."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import changelog as h
import package as p

class History(unittest.TestCase):
    def setUp(self):
        self.doc,self.version=h.load()
        self.digest='d'*64
        self.body=h.notes(self.doc,self.version,self.digest)
        self.tag='v'+self.version
        self.asset={'id':21,'name':'terminal-reader-'+self.tag+'.zip','size':123,'digest':'sha256:'+self.digest,'state':'uploaded'}
        self.meta={'id':12,'tag_name':self.tag,'target_commitish':'a'*40,'name':'Terminal Reader '+self.tag,'draft':True,'prerelease':False,'body':self.body.decode(),'assets':[self.asset]}
    def verify(self,meta):
        return h.verify_release(json.dumps(meta).encode(),self.body,self.version,'a'*40,True,12,self.asset['name'],123,self.digest)
    def test_views(self):
        h.check(ROOT,self.doc)
        self.assertIn(b'Installed',h.page(self.doc))
        self.assertNotIn(b'<script',h.page(self.doc))
        self.assertNotIn(b'https:',h.page(self.doc))
        self.assertEqual(self.verify(self.meta),21)
    def test_text(self):
        for bad in ['https://example.com','HTTP://example.com','www.example.com','[click](https://example.com)','![img](https://example.com)','@owner','**bold**','hello\x7f','hello\u202e','hello\nworld','1. list','hello@example.com']:
            with self.subTest(bad=bad),self.assertRaises(ValueError):h.plain(bad)
        h.plain("What's new (offline), with a reader.")
    def test_shape(self):
        for key,val in [('schema',True),('releases',[]),('unknown',0)]:
            d=copy.deepcopy(self.doc);d[key]=val
            with self.assertRaises(ValueError):h.validate(d,self.version)
        for val in ['2026-02-30','2027-01-2']:
            d=copy.deepcopy(self.doc);d['releases'][0]['date']=val
            with self.assertRaises(ValueError):h.validate(d,self.version)
        with self.assertRaises(ValueError):h.parse(b'{"a":1,"a":2}')
    def test_metadata(self):
        for key,bad in [('id',13),('tag_name','v9.9.9'),('target_commitish','b'*40),('name','other'),('draft',False),('prerelease',True),('body',self.body.decode().rstrip('\n')),('body',self.body.decode()+'\n'),('assets',[])]:
            d=copy.deepcopy(self.meta);d[key]=bad
            with self.subTest(key=key),self.assertRaises(ValueError):self.verify(d)
        for key,bad in [('id',True),('size',False),('digest','sha256:'+'a'*64),('state','new'),('name','wrong.zip')]:
            d=copy.deepcopy(self.meta);d['assets'][0][key]=bad
            with self.subTest(key=key),self.assertRaises(ValueError):self.verify(d)
    def test_zip(self):
        files={'a.txt':b'one','b.txt':b'two'}
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'x.zip'
            def archive(entries):
                with zipfile.ZipFile(f,'w') as z:
                    for name,data,mode in entries:
                        i=zipfile.ZipInfo(name,(1980,1,1,0,0,0));i.create_system=3;i.external_attr=mode<<16
                        z.writestr(i,data)
            valid=[(k,v,0o100644) for k,v in files.items()]
            archive(valid);p.verify(f,files)
            f.write_bytes(f.read_bytes()+b"trailing")
            with self.assertRaises(ValueError):p.verify(f,files)
            for entries in [valid+[('else',b'',0o100644)],valid[::-1],[('a.txt',b'bad',0o100644),valid[1]],[('a.txt',b'one',0o120777),valid[1]],[('a.txt',b'one',0o100644),('../b.txt',b'two',0o100644)]]:
                archive(entries)
                with self.assertRaises(ValueError):p.verify(f,files)
if __name__=='__main__':unittest.main()
