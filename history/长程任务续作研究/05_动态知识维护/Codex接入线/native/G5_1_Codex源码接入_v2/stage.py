"""Build a scratch-only Cargo directory source from lockfile checksums and pinned archives."""
import pathlib,hashlib,json,tomllib,re,subprocess,os,time
from pathlib import Path
root=Path.cwd()
archives=root/'dl'
target=root/'vendor'
sources=tomllib.loads((root/'pristine/codex-rs/Cargo.lock').read_text())['package']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cfg=['[source.crates-io]','replace-with="local-registry"','[source.local-registry]',f'directory="{target}"']
git={}
for obj in sources:
    uri=obj.get('source','')
    if not uri.startswith('git+'):continue
    url,rev=uri[4:].split('?rev=')
    rev,commit=rev.split('#')
    assert commit==rev
    home=root/'upstream'/commit
    key='g'+commit[:8]
    if key not in git:
        cfg+=['[source.'+key+']',f'git="{url}"',f'rev="{commit}"',f'replace-with="local-{key}"',
              '[source.local-'+key+']',f'directory="{root/key}"']
        (root/key).mkdir(exist_ok=True)
        git[key]=dict(url=url,commit=commit,archive_sha256=sha(archives/(commit+'.tgz')),packages=[])
    name=obj['name']
    for f in home.rglob('Cargo.toml'):
        try:meta=tomllib.loads(f.read_text())['package']
        except Exception:continue
        if meta.get('name')==name:
            sub=f.parent
            (sub/'.cargo-checksum.json').write_text('{"package":null,"files":{}}')
            dst=root/key/name
            if not dst.exists():dst.symlink_to(sub,target_is_directory=True)
            if not (root/key/'Cargo.toml').exists():
                for parent in [sub,*sub.parents]:
                    if parent==root:break
                    manifest=parent/'Cargo.toml'
                    if manifest.is_file() and '[workspace]' in manifest.read_text():
                        (root/key/'Cargo.toml').symlink_to(manifest)
                        break
            git[key]['packages'].append(name)
            break
    else:raise ValueError(name)
(root/'cargo-home/config.toml').write_text('\n'.join(cfg)+'\n')
(root/'pins.json').write_text(json.dumps(git,indent=1))
pending=[o for o in sources if o.get('checksum')]
for tick in range(130):
    left=[]
    for o in pending:
        n,v,h=o['name'],o['version'],o['checksum']
        src=archives/(n+'--'+v+'.crate')
        out=target/(n+'-'+v)
        check=out/'.cargo-checksum.json'
        if check.exists():continue
        if not src.exists():left.append(o);continue
        assert sha(src)==h,n
        subprocess.run(['/usr/bin/tar','-xzf',str(src),'-C',str(target)],check=True)
        check.write_text(json.dumps({'package':h,'files':{}}))
    pending=left
    if not pending:break
    if tick%10==0:print('pending',len(left),[p['name'] for p in left[:5]],flush=True)
    time.sleep(1)
print('remaining',len(pending),[k['name'] for k in pending[:15]])
