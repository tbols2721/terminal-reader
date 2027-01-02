#!/usr/bin/env python3
"""Build and verify the deterministic installable ZIP from committed runtime bytes."""
import argparse
import io
import os
import tempfile
from pathlib import Path
import subprocess
import sys
import zipfile
import changelog as history

ROOT=Path(__file__).resolve().parent.parent
MAX_PACKAGE=4*1024*1024
NAMES=tuple(sorted((
    "manifest.json", "background.js", "extract.js", "reader.css", "reader.html",
    "reader.js", "sanitize.js", "search.js", "changelog.html", "changelog.json",
    "icons/16.png", "icons/32.png", "icons/48.png", "icons/128.png",
    "vendor/Readability.js", "vendor/Readability-LICENSE",
    "LICENSE", "NOTICE.md", "PRIVACY.md",
)))

def need(ok,message):
    if not ok:raise ValueError(message)

def tracked(name):
    row=subprocess.check_output(["git","ls-tree","-z","HEAD","--",name],cwd=ROOT)
    expected_suffix=(b'\t'+name.encode()+b'\0')
    need(row.startswith(b'100644 blob ') and row.endswith(expected_suffix) and row.count(b'\0')==1,'Non-regular or missing tracked runtime file: '+name)
    data=subprocess.check_output(["git","show","HEAD:"+name],cwd=ROOT)
    need(len(data)<=MAX_PACKAGE,'Tracked file too large: '+name)
    return data

def expected():
    files={name:tracked(name) for name in NAMES}
    manifest=history.parse(files['manifest.json'])
    package=history.parse(tracked('package.json'));lock=history.parse(tracked('package-lock.json'))
    version=manifest['version'];history.version(version)
    need(package['version']==lock['version']==lock['packages']['']['version']==version,'Version metadata mismatch')
    need(manifest['background']['service_worker'] in files and set(manifest['icons'].values()).issubset(files)
         and set(manifest['action']['default_icon'].values()).issubset(files),'Unpackaged manifest resource')
    doc=history.validate(history.parse(files['changelog.json']),version)
    need(files['changelog.json']==history.canonical(doc) and files['changelog.html']==history.page(doc)
         and tracked('CHANGELOG.md')==history.markdown(doc),'Invalid committed canonical history')
    need(sum(map(len,files.values()))<=MAX_PACKAGE,'Package payload too large')
    return version,files

def zip_bytes(files):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_STORED) as archive:
        for name,data in files.items():
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.compress_type=zipfile.ZIP_STORED
            info.external_attr=0o100644<<16
            archive.writestr(info,data)
    return buffer.getvalue()

def verify(path,files):
    need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=MAX_PACKAGE,'Invalid package file')
    with zipfile.ZipFile(path) as archive:
        members=archive.infolist()
        need(tuple(m.filename for m in members)==tuple(files) and not archive.comment,'Unexpected, duplicate or out-of-order ZIP paths')
        for m in members:
            need(m.orig_filename==m.filename and not m.is_dir() and m.create_system==3 and
                 m.external_attr==0o100644<<16 and m.date_time==(1980,1,1,0,0,0) and not m.extra and not m.comment and
                 m.compress_type==zipfile.ZIP_STORED and not (m.flag_bits&1) and
                 m.file_size==m.compress_size==len(files[m.filename]),'Noncanonical ZIP entry metadata')
            need(archive.read(m)==files[m.filename],'ZIP member differs from committed runtime: '+m.filename)
        need(archive.testzip() is None,'ZIP CRC/name mismatch')
    need(path.read_bytes()==zip_bytes(files),'Noncanonical ZIP bytes or trailing data')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    version,files=expected()
    if args.verify:
        verify(args.verify,files);print('Verified exact committed runtime ZIP');return
    out=ROOT/f'terminal-reader-v{version}.zip'
    need(not out.is_symlink(),'Refuse symlink output')
    with tempfile.NamedTemporaryFile(dir=ROOT,prefix='.terminal-package-',delete=False) as temp:
        scratch=Path(temp.name)
        try:
            temp.write(zip_bytes(files));temp.flush()
            verify(scratch,files)
            os.replace(scratch,out)
        finally:
            if scratch.exists():scratch.unlink()
    print(out.name)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,RecursionError,zipfile.BadZipFile,subprocess.CalledProcessError) as e:
        sys.exit('Package validation failed: '+str(e))
