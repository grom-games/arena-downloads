import importlib.util, pathlib, tempfile, json, hashlib
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('publisher',pathlib.Path(__file__).with_name('publish-approved-pair.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as t:
 p=pathlib.Path(t).resolve(); source=p/'source'; source.mkdir(); web=p/'web'; web.mkdir(); commit='a'*40
 # Stub tests publication mechanics; actual release verification is done by game repo.
 verifier=p/'fixture-verifier.py';verifier.write_text('import sys;assert sys.argv[1]=="verify"\n')
 names=m.file_names(commit)
 def write_asset(name,data):
  (source/name).write_bytes(data)
  (source/(name+'.sha256')).write_text(hashlib.sha256(data).hexdigest()+'  '+name+'\n')
 for n in names.values():write_asset(n,('fixture '+n).encode())
 events=[];sync=m.sync_dir;rename=m.os.rename;replace=m.os.replace
 def trace_sync(path):events.append(('sync',pathlib.Path(path)));sync(path)
 def trace_rename(a,b):events.append(('rename',pathlib.Path(b)));rename(a,b)
 def trace_replace(a,b):events.append(('replace',pathlib.Path(b)));replace(a,b)
 with patch.object(m,'sync_dir',side_effect=trace_sync),patch.object(m.os,'rename',side_effect=trace_rename),patch.object(m.os,'replace',side_effect=trace_replace):
  result=m.publish(source,web,'0.1.0-beta',commit,verifier)
 releases=web/'releases';pointer=releases/'current.json';before=pointer.read_bytes();assert json.loads(before)==result
 target=releases/'0.1.0-beta';r=events.index(('rename',target));q=events.index(('replace',pointer))
 assert any(e[0]=='sync' and e[1].name=='release' for e in events[:r])
 assert ('sync',releases) in events[r+1:q] and ('sync',releases) in events[q+1:]
 for a in result['platforms'].values():assert (web/a['url']).exists()
 bad=names['windows'];original=(source/bad).read_bytes();(source/(bad+'.sha256')).write_text('bad')
 try:m.publish(source,web,'0.1.1-beta',commit,verifier);raise AssertionError('accepted invalid file')
 except ValueError:pass
 assert pointer.read_bytes()==before and not (releases/'0.1.1-beta').exists()
 write_asset(bad,original)
 # Crash or write failure between installed directory and manifest promotion.
 try:
  with patch.object(m.os,'replace',side_effect=OSError('simulated transient failure')):
   m.publish(source,web,'0.1.1-beta',commit,verifier)
  raise AssertionError('failure ignored')
 except OSError:pass
 target=releases/'0.1.1-beta';assert target.is_dir() and pointer.read_bytes()==before
 inode=(target/bad).stat().st_ino
 result=m.publish(source,web,'0.1.1-beta',commit,verifier)
 assert json.loads(pointer.read_bytes())==result and (target/bad).stat().st_ino==inode
 # An identical approved retry may promote but never replaces files.
 result=m.publish(source,web,'0.1.1-beta',commit,verifier)
 assert (target/bad).stat().st_ino==inode
 before=pointer.read_bytes()
 # Even a different valid approved pair cannot overwrite a version.
 write_asset(bad,b'different valid fixture')
 try:m.publish(source,web,'0.1.1-beta',commit,verifier);raise AssertionError('replacement allowed')
 except FileExistsError:pass
 assert pointer.read_bytes()==before and (target/bad).read_bytes()==original
 write_asset(bad,original)
 # Damaged installed version cannot be advertised by retry.
 (target/bad).write_bytes(b'corrupt')
 try:m.publish(source,web,'0.1.1-beta',commit,verifier);raise AssertionError('corrupt version accepted')
 except ValueError:pass
 assert pointer.read_bytes()==before
 print('PASS: durable publish ordering, interruption recovery, checksum rejection, prior manifest retained, immutable releases')
