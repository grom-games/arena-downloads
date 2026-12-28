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
def sync_dir(path):
    # Publication is hosted on a POSIX filesystem. Fail closed if durable
    # directory sync is unavailable, rather than advertise an unpersisted pair.
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def sync_file(path):
    with path.open('rb') as f:os.fsync(f.fileno())

def checked_pair(directory, commit, verifier):
    artifacts={}
    for key,name in file_names(commit).items():
        original=directory/name; side=directory/(name+'.sha256')
        if original.is_symlink() or side.is_symlink() or not original.is_file() or not side.is_file():
            raise ValueError(f'Missing or unsafe {name} or checksum')
        code=digest(original)
        if side.read_text(encoding='ascii').strip()!=f'{code}  {name}':
            raise ValueError(f'Checksum mismatch {name}')
        subprocess.run([sys.executable,str(verifier),'verify','--platform',PLATFORMS[key],'--commit',commit,'--output',str(original)],check=True)
        artifacts[key]={'name':name,'sha256':code,'bytes':original.stat().st_size}
    return artifacts

def publish(source, root, version, commit, verifier):
    if not VERSION.fullmatch(version) or not SHA.fullmatch(commit):raise ValueError('Invalid version or commit')
    root=root.resolve(); releases=root/'releases'; releases.mkdir(parents=True,exist_ok=True)
    sync_dir(root)
    target=releases/version
    expected=checked_pair(source,commit,verifier)
    names={n for item in expected.values() for n in (item['name'],item['name']+'.sha256')}
    with tempfile.TemporaryDirectory(prefix='.stage-',dir=releases) as tmp:
        tmp=pathlib.Path(tmp)
        if target.exists() or target.is_symlink():
            # Recover an interrupted publish without ever overwriting a version.
            # The same exact approved pair must exist and pass the game verifier.
            if target.is_symlink() or not target.is_dir() or {p.name for p in target.iterdir()}!=names:
                raise FileExistsError(f'Immutable release differs: {version}')
            actual=checked_pair(target,commit,verifier)
            if actual!=expected:raise FileExistsError(f'Immutable release differs: {version}')
            for f in target.iterdir():sync_file(f)
            sync_dir(target)
        else:
            staged=tmp/'release'; staged.mkdir()
            for name in names:shutil.copyfile(source/name,staged/name)
            if checked_pair(staged,commit,verifier)!=expected:raise ValueError('Copy verification failed')
            for f in staged.iterdir():sync_file(f)
            sync_dir(staged)
            os.rename(staged,target)
            sync_dir(tmp)
        # Persist the installed pair before any manifest reference can survive.
        sync_dir(releases)
        artifacts={key:{'url':f"releases/{version}/{item['name']}",'sha256':item['sha256'],'bytes':item['bytes']} for key,item in expected.items()}
        manifest={'schema':1,'status':'ready','version':version,'commit':commit,'published_at':datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00','Z'),'platforms':artifacts}
        pointer=tmp/'current.json'
        pointer.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        sync_file(pointer)
        sync_dir(tmp)
        os.replace(pointer,releases/'current.json')
        sync_dir(releases)
    # The temporary directory cleanup must not compromise the durable pointer.
    sync_dir(releases)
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
