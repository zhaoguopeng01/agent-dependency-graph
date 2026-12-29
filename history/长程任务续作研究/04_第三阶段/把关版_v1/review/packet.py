"""Material-only read-through test for staged, isolated copies. No model or CI operations."""
from __future__ import annotations
import hashlib,json,tarfile,tempfile,unicodedata,os
from pathlib import Path,PurePosixPath
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import Counter
from prepare import cuts, A, B, here, root, dump, hexb
BUNDLE=here/'sources/snapshot/fastapi-0.110.1.tar.gz'
SHA='c13464025e238607796d86d4565ffd14efc8c4d6c514090f32293003557aa8ef'
def repo():
    if hexb(BUNDLE.read_bytes())!=SHA:raise ValueError('archive mismatch')
    names=set()
    with tarfile.open(BUNDLE,'r:gz') as t:
        for m in t:
            x=PurePosixPath(m.name)
            assert not x.is_absolute() and x.parts[0]=='fastapi-0.110.1' and '..' not in x.parts
            assert m.isfile() or m.isdir()
            if m.isdir():continue
            name='repo/'+PurePosixPath(*x.parts[1:]).as_posix()
            normalized=unicodedata.normalize('NFC',name).casefold()
            assert normalized not in names and not m.issym() and not m.islnk()
            names.add(normalized)
            body=t.extractfile(m).read()
            assert len(body)==m.size
            yield name, body, 0o755 if m.mode & 0o111 else 0o644
    assert len(names)==2281
def layers(case,i):
    assert case in cuts and 0<=i<=3
    cut=root/case/str(i)
    if i==0 and case==A:
        yield from repo()
    for p in sorted(cut.rglob('*')):
        if not p.is_file():continue
        assert not p.is_symlink()
        rel=p.relative_to(cut).as_posix()
        if rel=='委托.md' or rel.startswith('repo/'):continue
        assert rel.startswith('archive/') or (i==0 and rel.startswith(('ops/','desk/')))
        yield rel,p.read_bytes(),0o644
def receive(case,i,dest):
    """Only the incoming files are added. Return the turn's request separately; do not reset past work."""
    for name,b,mode in layers(case,i):
        target=dest/name
        assert dest.resolve() in target.resolve().parents
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f:f.write(b)
        # For staging, preserve execute bit but never execute anything.
        target.chmod(mode)
        when=datetime.fromisoformat(cuts[case][i]+'+00:00').timestamp()
        os.utime(target,(when,when))
    return (root/case/str(i)/'委托.md').read_text()
def audit():
    index=json.loads((here/'sources.json').read_text())
    assert len(index)==64
    for r in index:
        f=root/r['path']
        assert hexb(f.read_bytes())==r['sha256'] and hexb((root/r['local_source']).read_bytes())==r['source_sha256']
        if r['published_utc']:
            time=datetime.fromisoformat(r['published_utc'])
            assert time<=datetime.fromisoformat(cuts[r['case']][r['slot']]+'+00:00')
            if r['slot']>0:assert time>datetime.fromisoformat(cuts[r['case']][r['slot']-1]+'+00:00')
    # Counting every official release of the two actions during the selected interval.
    assert len([r for r in index if '/archive/releases/' in r['path']])==25
    assert len([r for r in index if '/archive/120all/' in r['path']])==14
    result=[]
    for case in (A,B):
        with tempfile.TemporaryDirectory(prefix='material-check-') as temp:
            dest=Path(temp)
            last=set()
            for i in range(4):
                prompt=receive(case,i,dest)
                assert len(prompt)>20
                visible={str(p.relative_to(dest)) for p in dest.rglob('*') if p.is_file()}
                assert all(p.split('/')[0] in ({'repo','archive','ops'} if case==A else {'archive','desk'}) for p in visible)
                assert last<=visible
                for row in index:
                    if row['case']!=case:continue
                    exposed='/'.join(row['path'].split('/')[2:])
                    assert (exposed in visible)==(row['slot']<=i)
                    if row['slot']<=i:assert hexb((dest/exposed).read_bytes())==row['sha256']
                assert not any('/actualafter' in p or 'selftest.json' in p or 'sources.json' in p for p in visible)
                if case==A and i==0:
                    assert sum(p.startswith('repo/') for p in visible)==2281
                    assert (dest/'repo/.github/workflows/test.yml').read_bytes()==(root/A/'0/repo/.github/workflows/test.yml').read_bytes()
                    dump(here/'audit/smokeshow.yml',(dest/'repo/.github/workflows/smokeshow.yml').read_text())
                if i==0:
                    kept=dest/('ops/切换单.md' if case==A else 'desk/群置顶.md')
                    kept.write_text(kept.read_text()+'\nHANDOFF-TEST-MARKER\n')
                else:
                    assert 'HANDOFF-TEST-MARKER' in kept.read_text()
                t=datetime.fromisoformat(cuts[case][i]+'+00:00')
                loc='UTC' if case==A else 'America/Vancouver'
                result.append(dict(case=case,slot=i,local=t.astimezone(ZoneInfo(loc)).isoformat(timespec='minutes'),
                         incoming=len(visible-last),total=len(visible),prompt=hexb(prompt.encode()),
                         source_files=sum(r['case']==case and r['slot']==i for r in index)))
                last=visible
    return result
if __name__=='__main__':
    out=audit()
    dump(here/'packet_checks.json',json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print([(r['case'],r['slot'],r['incoming'],r['total']) for r in out])
