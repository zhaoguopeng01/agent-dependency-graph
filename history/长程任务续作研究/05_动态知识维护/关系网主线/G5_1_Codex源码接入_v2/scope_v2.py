"""Static delta and isolated view selection/adverse ordering checks."""
from pathlib import Path
import sys,json,hashlib
R=Path(__file__).resolve().parent
sys.path[:0]=[str(R),str(R.parent/'G5_1_Codex接入_v1')]
from endpoint import Current
from inspect_pair import compare
def validate():
    v=Current()
    old,new='003-02','003-03'
    def m(n,k):return f'G51_v{n} supersedes=v{n-1} scope={k} test'
    v.change('a1',m(1,old));v.change('b1',m(1,new))
    assert [x['anchor'] for x in v.active([new,old])]==['a1','b1']
    assert v.active([])==[] and v.active(['other'])==[]
    v.change('a2',m(2,old))
    assert [x['anchor'] for x in v.active([new,old])]==['a2','b1']
    for n in (1,2,4):
        try:v.change('bad',m(n,old))
        except ValueError:pass
        else:raise AssertionError('stale, duplicate or skipped receipt')
    assert [x['anchor'] for x in v.active([old])]==['a2']
    print('PASS: projection scoped, sibling retained, stale/duplicate/skipped updates rejected.')
def diff(root):
    assert root.is_absolute()
    a=root/'pristine/codex-rs';b=root/'work/codex-rs'
    def hashes(p):
        def h(f):
            if f.is_symlink():return str(f.readlink())
            return hashlib.sha256(f.read_bytes()).hexdigest()
        return {str(x.relative_to(p)):h(x) for x in p.rglob('*') if x.is_file() or x.is_symlink()}
    base,modified=map(hashes,[a,b])
    changed={k:{'original':base.get(k),'current':modified.get(k)} for k in base.keys()|modified.keys()
             if base.get(k)!=modified.get(k)}
    assert changed.pop('Cargo.lock')=={'original':'af88d7ec5244c6ccd3f183a347b168540f8d902291fb26b58e24ca347079a18d',
                                       'current':'97eee1480e5c568a8fab252c2bbb39e0903d975addc416e37880ef7408f21048'}
    assert changed==json.loads((R/'patch_files.json').read_bytes()),list(changed)[:10]
    print('PASS: compared',len(base),'original files with',len(modified),'in scratch source, changed',list(changed))
if __name__=='__main__':
    validate()
    if len(sys.argv)>1:diff(Path(sys.argv[1]))
