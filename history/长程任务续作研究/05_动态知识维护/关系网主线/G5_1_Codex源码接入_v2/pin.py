"""Register an isolated CLI after an offline build. No installed application paths."""
from pathlib import Path
import sys,os,re,hashlib,json,shutil,tomllib
p=Path(__file__).resolve().parent
tmp=Path(sys.argv[1]);name=sys.argv[2]
assert tmp.resolve()==tmp and re.fullmatch('/private/tmp/g51src_[A-Za-z0-9_]+',str(tmp))
assert name in ['base','research']
def sha(x):
    with x.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
a,b=(tmp/s/'codex-rs'/'Cargo.lock' for s in ['pristine','work'])
first=tomllib.loads(a.read_text())['package']
second=tomllib.loads(b.read_text())['package']
assert len(first)==len(second)
changed=[]
for x,y in zip(first,second):
    if x==y:continue
    assert 'source' not in x and x['version']=='0.0.0' and dict(x,version='0.179.0')==y
    changed.append(x['name'])
assert len(changed)==181
log=tmp/(name+'.log')
finished=[v.strip() for v in log.read_text().splitlines() if 'Finished ' in v]
assert finished and (tmp/'target/debug/codex').is_file()
manifest=p/'binaries.json'
obj=json.loads(manifest.read_text())
assert name not in obj and not (tmp/name).exists()
shutil.copyfile(tmp/'target/debug/codex',tmp/name)
obj[name]=sha(tmp/name)
manifest.write_text(json.dumps(obj,indent=2)+'\n')
data=dict(binary=name,sha256=obj[name],bytes=(tmp/name).stat().st_size,finished=finished[-1],
          rustc='1.99.1 (58cf8f9c3 2026-10-13)',cargo='1.99.1 (5f94df478 2026-08-27)',
          commit='def35dcf1e9d26e96d542cbe87d9db15d088cb6b',archive=sha(tmp/'upstream.tar.gz'),
          channel=sha(tmp/'channel.toml'),lockfile=sha(a),build_lockfile=sha(b),version_only_updates=changed,
          registry_count=sum('checksum' in t for t in first),git_count=sum(t.get('source','').startswith('git+') for t in first),
          compile_warnings=sorted(set(k for k in log.read_text().splitlines() if k.startswith('warning: ') and not k.startswith('warning: '+chr(96)))))
with (p/(name+'_build.json')).open('x') as f:json.dump(data,f,indent=1)
print(name,finished[-1],obj[name])
