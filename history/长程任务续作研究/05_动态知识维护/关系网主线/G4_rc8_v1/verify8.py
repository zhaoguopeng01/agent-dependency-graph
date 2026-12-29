"""Read-only verifier. Run in place with Python 3.13, -B. No new calls, web or time samples."""
from pathlib import Path
import hashlib,re,json,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
P=Path(__file__).resolve().parent
G=P.parent
def load(path):return json.loads(path.read_bytes())
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest():
    return ''.join(hashfile(p)+'  '+p.relative_to(P).as_posix()+'\n' for p in sorted(P.rglob('*'))
                   if p.is_file() and p!=P/'SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts)
def seal():
    assert (P/'SHA256SUMS').read_text()==manifest()
    for k,h in load(G/'登记快照_v9.json')['核对'].items():assert hashfile(G/k)==h,k
    for k,h in load(P/'版本记录.json')['上游'].items():assert hashfile(G/k)==h,k
def audit():
    design=G/'G4_rc8_设计稿_v1';r=load(design/'设计登记.json')
    assert hashfile(G/'登记快照_v8.json')==r['父本快照']
    for k,h in r['设计文件'].items():assert hashfile(design/k)==h,k
    for k,h in load(G/'登记快照_v8.json')['核对'].items():assert hashfile(G/k)==h,k
    links=0
    for f in [*P.rglob('*.md'),G/'版本台账.md',G.parent/'阶段进度.md']:
        for link in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if link.startswith(('https://','http://','#','mailto:')):continue
            target=(f.parent/link.split('#')[0]).resolve()
            assert G.parent.parent in target.parents and target.exists(),(f,link)
            links+=1
    print('design and parent locked;',links,'links',flush=True)
def run(p):
    p=(P/p).resolve()
    a=subprocess.run([sys.executable,'-B',str(p)],cwd=p.parent,capture_output=True,text=True)
    if a.returncode:raise RuntimeError((p,a.stdout[-1500:],a.stderr[-2600:]))
    print('ok',p.name,(a.stdout.strip().splitlines() or ['exit 0'])[-1][:190],flush=True)
def main():
    if not __debug__:raise ValueError('requires enabled assertions')
    pre=sys.argv[1:]==['--pre']
    if not pre:seal()
    audit()
    for batch in (['../G4_集成_v1/verify.py','../G4_rc7_v1/verify7.py','env_wcag/verify.py','env_review/wcag_scan.py'],
                  ['before_fix/case.py','checks8.py','open_text/verify_text8.py','textbridge8.py'],
                  ['check_air8.py','audit8.py','cost8.py'],['recovery8.py']):
        with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(run,batch))
    if not pre:seal()
    print('G4-rc8.r1 offline verified',len(manifest().splitlines()),'files. No agent deliveries.')
if __name__=='__main__':main()
