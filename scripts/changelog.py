#!/usr/bin/env python3
"""Canonical offline history and release notes; no network or browser data."""
import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MAX_LEDGER = 128_000

def need(ok, message):
    if not ok:
        raise ValueError(message)

def unique(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, 'Duplicate JSON key')
        out[key] = value
    return out

def parse(raw):
    need(0 < len(raw) <= MAX_LEDGER, 'Invalid JSON size')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Non-finite JSON')))

def version(text):
    need(type(text) is str and re.fullmatch(r'(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})',text),
         'Invalid extension version')
    parts=tuple(map(int,text.split('.')))
    need(any(parts) and max(parts)<=65535,'Invalid version range')
    return parts

def plain(value):
    need(type(value) is str and 1 <= len(value) <= 500 and value.strip()==value and
         re.fullmatch(r"""[A-Za-z0-9][A-Za-z0-9 .,:;!?'"()/+&-]*""",value) and
         not re.match(r'^[0-9]+[.)] ',value) and
         not re.search(r'(?i)(?:\b[a-z][a-z0-9+.-]*\s*:|\bwww\.|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,63}\b|\d{3}[- .]?\d{3}[- .]?\d{4}|[A-Za-z0-9]{28,})',value),
         'Invalid plain-text note')

def validate(doc,current):
    need(type(doc) is dict and set(doc)=={'schema','releases'} and type(doc['schema']) is int and doc['schema']==1,'Invalid specification')
    rows=doc['releases'];need(type(rows) is list and 1<=len(rows)<=256,'Invalid history length')
    previous_version=previous_date=None
    for row in rows:
        need(type(row) is dict and set(row)=={'version','date','changes'},'Invalid release row')
        v=version(row['version'])
        need(type(row['date']) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', row['date']),'Invalid date')
        d=date.fromisoformat(row['date'])
        need(previous_version is None or v<previous_version and d<=previous_date,'Release order invalid')
        previous_version,previous_date=v,d
        changes=row['changes'];need(type(changes) is list and 1<=len(changes)<=12,'Invalid change count')
        for change in changes:plain(change)
        need(len(set(changes))==len(changes),'Duplicate note')
    need(rows[0]['version']==current,'Installed version must lead history')
    return doc

def canonical(doc):
    return (json.dumps(doc,ensure_ascii=True,indent=2,allow_nan=False)+'\n').encode()

def load(root=ROOT):
    current=parse((root/'manifest.json').read_bytes())['version']
    pkg=parse((root/'package.json').read_bytes())
    lock=parse((root/'package-lock.json').read_bytes())
    need(pkg['version']==lock['version']==lock['packages']['']['version']==current,'Version metadata mismatch')
    raw=(root/'changelog.json').read_bytes()
    doc=validate(parse(raw),current)
    need(raw==canonical(doc),'Changelog JSON must be canonical')
    return doc,current

def bullets(changes):
    return '\n'.join('- '+change for change in changes)

def markdown(doc):
    lines=['# Terminal Reader changelog','','Generated from `changelog.json`. Dates are UTC source notes or verified historical release dates. The newest source entry is not a claim of publication.','']
    for row in doc['releases']:
        lines.extend([f"## {row['version']} · {row['date']}",'',bullets(row['changes']),''])
    return ('\n'.join(lines).rstrip('\n')+'\n').encode()

def page(doc):
    enc=html.escape
    lines=['<!doctype html>','<html lang="en">','<head>','  <meta charset="utf-8">',
           '  <meta name="viewport" content="width=device-width, initial-scale=1">',
           '  <title>What&#x27;s new - Terminal Reader</title>','  <link rel="stylesheet" href="reader.css">',
           '</head>','<body class="release-history">','  <main>',
           '    <p class="history-brand">Terminal Reader</p>',"    <h1>What's new</h1>",
           '    <p>Changes included in this installed extension. Available offline. Close this tab to return to your article.</p>']
    for i,row in enumerate(doc['releases']):
        v=enc(row['version']);d=enc(row['date'])
        lines.extend([f'    <section data-version="{v}" aria-labelledby="version-{v}">',
                      f'      <h2 id="version-{v}">{v}'+(' · Installed' if i==0 else '')+'</h2>',
                      f'      <p><time datetime="{d}">{d}</time></p>','      <ul>'])
        lines.extend(f'        <li>{enc(text)}</li>' for text in row['changes'])
        lines.extend(['      </ul>','    </section>'])
    lines.extend(['  </main>','</body>','</html>',''])
    return ('\n'.join(lines)).encode()

def outputs(doc):
    return {'CHANGELOG.md':markdown(doc),'changelog.html':page(doc)}

def check(root,doc,write=False):
    for name,expected in outputs(doc).items():
        p=root/name
        if write:p.write_bytes(expected)
        else:need(p.read_bytes()==expected,'Stale generated view: '+name)

def notes(doc,current,digest):
    validate(doc,current);need(type(digest) is str and re.fullmatch('[0-9a-f]{64}',digest),'Invalid ZIP checksum')
    return ("## What's new in "+current+'\n\n'+bullets(doc['releases'][0]['changes'])+
            "\n\n## Install or update\n\nLoad the extracted ZIP or cloned repository root once using Chrome's Load unpacked. "
            "Keep the same folder, run `git pull --ff-only` for a Git checkout, then reload the existing extension. No build is needed.\n\n"
            "See the [README](https://github.com/tbols2721/terminal-reader#readme).\n\n"
            "SHA-256 of the ZIP: `"+digest+"`\n").encode()

def verify_release(raw,expected_body,current,target,draft,release_id,asset_name,asset_size,asset_digest):
    need(0<len(raw)<=4*MAX_LEDGER and type(release_id) is int and release_id>0 and type(draft) is bool and re.fullmatch('[a-f0-9]{40}',target),'Invalid expected release state')
    data=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
    need(type(data) is dict and type(data.get('id')) is int and data['id']==release_id and
         data.get('tag_name')=='v'+current and data.get('target_commitish')==target and
         data.get('name')=='Terminal Reader v'+current and data.get('draft') is draft and data.get('prerelease') is False,'Wrong release identity or state')
    need(type(data.get('body')) is str and data['body'].encode()==expected_body,'Release body differs from canonical notes')
    a=data.get('assets');need(type(a) is list and len(a)==1 and type(a[0]) is dict,'Wrong asset count')
    item=a[0]
    need(item.get('name')==asset_name and type(item.get('id')) is int and item['id']>0 and
         type(item.get('size')) is int and item['size']==asset_size and item.get('digest')=='sha256:'+asset_digest and
         item.get('state')=='uploaded','Wrong asset identity, digest, size or upload state')
    return item['id']

def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--write',action='store_true')
    mode.add_argument('--notes')
    mode.add_argument('--verify-release',nargs=7,metavar=('METADATA','NOTES','TARGET_SHA','STATE','RELEASE_ID','SIZE','SHA256'))
    args=p.parse_args()
    doc,current=load()
    check(ROOT,doc,args.write)
    if args.notes:sys.stdout.buffer.write(notes(doc,current,args.notes))
    elif args.verify_release:
        meta,body,target,state,identity,size,digest=args.verify_release
        need(state in ('draft','public') and re.fullmatch('[1-9][0-9]{0,19}',identity) and re.fullmatch('[1-9][0-9]{0,8}',size),'Invalid release identity argument')
        need(re.fullmatch('[0-9a-f]{64}',digest),'Invalid digest')
        print(verify_release(Path(meta).read_bytes(),Path(body).read_bytes(),current,target,state=='draft',int(identity),'terminal-reader-v'+current+'.zip',int(size),digest))

if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,OSError,KeyError,RecursionError) as e:sys.exit('Release history validation failed: '+str(e))
