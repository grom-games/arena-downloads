import importlib.util, pathlib, tempfile, json, hashlib, sys
spec=importlib.util.spec_from_file_location('publisher',pathlib.Path(__file__).with_name('publish-approved-pair.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as t:
 p=pathlib.Path(t); source=p/'source'; source.mkdir(); web=p/'web'; web.mkdir(); commit='a'*40
 # This stub represents an already-tested external official verifier; the test
 # exercises publication ordering, checksum checks, immutable version and rollback.
 verifier=p/'fixture-verifier.py';verifier.write_text('import sys;assert sys.argv[1]=="verify"\n')
 names=m.file_names(commit)
 for n in names.values():
  (source/n).write_bytes(('fixture '+n).encode());(source/(n+'.sha256')).write_text(hashlib.sha256((source/n).read_bytes()).hexdigest()+'  '+n+'\n')
 result=m.publish(source,web,'0.1.0-beta',commit,verifier)
 pointer=web/'releases/current.json';before=pointer.read_bytes();assert json.loads(before)==result
 for a in result['platforms'].values():assert (web/a['url']).exists()
 bad=names['windows'];(source/(bad+'.sha256')).write_text('bad')
 try:m.publish(source,web,'0.1.1-beta',commit,verifier);raise AssertionError('accepted invalid file')
 except ValueError:pass
 assert pointer.read_bytes()==before and not (web/'releases/0.1.1-beta').exists()
 try:m.publish(source,web,'0.1.0-beta',commit,verifier);raise AssertionError('replacement allowed')
 except FileExistsError:pass
 print('PASS: matching pair, checksum rejection, old manifest retained, immutable releases')
