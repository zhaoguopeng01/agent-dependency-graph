"""Read-only imports from the sealed G5.2 candidate, never its command driver."""
from pathlib import Path
import sys,os,json,hashlib
ROOT=Path(__file__).resolve().parent
LINE=ROOT.parent
BASE=LINE/'G5_2_v1'
SUP=LINE/'G5_2_真实采纳补验_v1'
V3=LINE/'G5_1_Codex真实采纳_v3'
PY312=Path('/Library/Frameworks/Python.framework/Versions/3.12/bin/python3')
VERSION='G5.3 / v4.r3'
def read(path):return json.loads(Path(path).read_bytes())
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(path,value):
    with Path(path).open('x') as f:
        json.dump(value,f,ensure_ascii=False,indent=1,sort_keys=True)
        f.write('\n')
def validate():
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode
    assert sha(ROOT/'01_设计与事前验收.md')=='f497fb5f5f6ddfce036e17be5b1f5d3949f574a37f74d320c27b09a0dee73936'
    for n,expected in [(24,'7385874cd8c705a98d6baf2362c39d4b02437ff5c9150b7f2ae9f0f605f042be'),(25,'97203233aa745cfa3df673f6d179b968d73a9b0e3c82757c24de3565b118f561')]:
        file=LINE/f'登记快照_v{n}.json'
        assert sha(file)==expected
        for k,d in read(file)['核对'].items():assert sha(LINE/k)==d,k
    frozen={}
    for target,n in ((V3,None),(BASE,851),(SUP,193)):
        rows=(target/'SHA256SUMS').read_text().splitlines()
        if n:assert len(rows)==n
        names=set()
        for line in rows:
            h,k=line.split('  ',1)
            p=target/k
            assert p.resolve().is_relative_to(target) and not p.is_symlink() and k not in names and sha(p)==h,k
            names.add(k)
        assert names=={p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file() and p!=target/'SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts}
        frozen[target.name]=dict(files=len(rows),sha256=sha(target/'SHA256SUMS'))
    return frozen
def bootstrap():
    sys.path[:0]=[str(BASE/'r2'),str(BASE/'lab'),str(BASE)]
    import runtime52,channel,g52,lab.typed,admission52
    for mod in (runtime52,channel,g52,lab.typed,admission52):
        if not Path(mod.__file__).resolve().is_relative_to(BASE):raise RuntimeError('cross-version import')
    return runtime52
if __name__=='__main__':
    print(validate())

