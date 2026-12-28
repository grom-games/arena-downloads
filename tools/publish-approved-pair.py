#!/usr/bin/env python3
"""Publish only an owner-approved matching Mac/Windows release; never collect retail data.
Run this on the eventual download host, with the official game's verifier.
No daemon, credential storage, or automatic approval is installed by this tool.
"""
import argparse, datetime, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile
PLATFORMS={'macos':'macos-arm64','windows':'windows-x86'}
VERSION=re.compile(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?\Z')
SHA=re.compile(r'[a-f0-9]{40}\Z')
REPO='grom-games/generals-ai-arena'
def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def file_names(commit):
    return {key:f'ArenaV2-{platform}-{commit}.zip' for key,platform in PLATFORMS.items()}
def publish(source, root, version, commit, verifier):
    if not VERSION.fullmatch(version) or not SHA.fullmatch(commit):raise ValueError('Invalid version or commit')
    root=root.resolve(); releases=root/'releases'; releases.mkdir(parents=True,exist_ok=True)
    target=releases/version
    if target.exists():raise FileExistsError(f'Immutable release already exists: {version}')
    files=file_names(commit); artifacts={}
    with tempfile.TemporaryDirectory(prefix='.stage-',dir=releases) as tmp:
        staged=pathlib.Path(tmp)/'release'; staged.mkdir()
        for key,name in files.items():
            original=source/name; side=source/(name+'.sha256')
            if not original.is_file() or not side.is_file():raise ValueError(f'Missing {name} or checksum')
            code=digest(original)
            if side.read_text(encoding='ascii').strip()!=f'{code}  {name}':raise ValueError(f'Checksum mismatch {name}')
            # The game repo's own verifier checks strict manifest, provenance,
            # every zip member/checksum and prohibits retail game assets.
            subprocess.run([sys.executable,str(verifier),'verify','--platform',PLATFORMS[key],'--commit',commit,'--output',str(original)],check=True)
            shutil.copyfile(original,staged/name); shutil.copyfile(side,staged/(name+'.sha256'))
            if digest(staged/name)!=code:raise ValueError('Copy verification failed')
            artifacts[key]={'url':f'releases/{version}/{name}','sha256':code,'bytes':(staged/name).stat().st_size}
        manifest={'schema':1,'status':'ready','version':version,'commit':commit,'published_at':datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00','Z'),'platforms':artifacts}
        for f in staged.iterdir():
            with f.open('rb') as h:os.fsync(h.fileno())
        os.rename(staged,target) # both assets exist before manifest can refer to them
        pointer=pathlib.Path(tmp)/'current.json'; pointer.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        with pointer.open('rb') as f:os.fsync(f.fileno())
        os.replace(pointer,releases/'current.json') # last, atomically expose the pair
    return manifest

def main():
    p=argparse.ArgumentParser(); p.add_argument('--version',required=True); p.add_argument('--commit',required=True); p.add_argument('--root',required=True,type=pathlib.Path);p.add_argument('--verifier',required=True,type=pathlib.Path);p.add_argument('--approved-tag',required=True,help='Exact owner-published GitHub release tag, not a branch')
    a=p.parse_args()
    if not VERSION.fullmatch(a.version) or not SHA.fullmatch(a.commit):p.error('invalid version/commit')
    # GitHub is private: caller supplies approved read-only release access in gh.
    # An explicit published tag is required. Never resolve a mutable branch.
    release=json.loads(subprocess.check_output(['gh','release','view',a.approved_tag,'--repo',REPO,'--json','isDraft,tagName,assets'],text=True))
    if release['isDraft'] or release['tagName']!=a.approved_tag:raise ValueError('Not an approved published release')
    actual=subprocess.check_output(['gh','api',f'repos/{REPO}/commits/{a.approved_tag}','--jq','.sha'],text=True).strip()
    if actual!=a.commit:raise ValueError('Approved tag does not match exact commit')
    expected=[n for filename in file_names(a.commit).values() for n in (filename,filename+'.sha256')]
    asset_names={x['name'] for x in release['assets']}
    if not set(expected)<=asset_names:raise ValueError('Published release is missing complete platform pair')
    with tempfile.TemporaryDirectory(prefix='arena-approved-') as tmp:
        for name in expected:subprocess.run(['gh','release','download',a.approved_tag,'--repo',REPO,'--dir',tmp,'--pattern',name],check=True)
        m=publish(pathlib.Path(tmp),a.root,a.version,a.commit,a.verifier.resolve(strict=True))
        print(f"Published verified pair {m['version']} ({m['commit']})")
if __name__=='__main__':main()
