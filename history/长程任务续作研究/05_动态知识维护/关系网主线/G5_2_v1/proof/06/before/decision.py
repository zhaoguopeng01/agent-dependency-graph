"""Seven rotated timings of the unchanged seven-project deterministic cohort.
The inherited exact projection excludes language, Codex, and network work.
Delta uses an in-memory SQLite file for 5.2 (no fsync). Others keep their
original in-process codecs. A byte is a logical byte as in the old protocol.
"""
import sys,gc,json,time,platform
from pathlib import Path
from statistics import median
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from g52 import G52
from vault52 import Vault52
import cohort51 as c
import measure51 as m
MODES=['G5','journal','content','G51','delta','audit','portable']
def execute(label,code,frames):
    if label in ('G5','journal','content'):return c.run(code,frames,label,True)
    if label=='G51':return c.run(code,frames,'delta',True)
    active=[]
    def factory():
        active.append(Vault52());return active[-1]
    with patch.object(c,'G51',G52),patch.object(c,'Vault',factory):
        try:return c.run(code,frames,label,True)
        finally:
            for v in active:v.close()
def check(raw):
    assert len(raw)==len(MODES)
    for rep in raw:
        assert set(rep)==set(c.PKG+c.CONF)
        for code,data in rep.items():
            assert set(data)==set(['input',*MODES])
            assert len(set(tuple(v['digest'] for v in data[x]) for x in MODES))==1
            assert len(set(tuple(v['runs'] for v in data[x]) for x in MODES))==1
        for meth in MODES:
            assert sum(r['runs'] for k in rep for r in rep[k][meth])==236
    with patch.object(m,'MODES',MODES):return m.summarize(raw)
def run():
    raw=[]
    for i in range(len(MODES)):
        batch={};codes=c.PKG+c.CONF
        for k in (codes if i%2==0 else codes[::-1]):
            start=c.clock();frames=list(c.inputs(k));rec=dict(input=c.lapse(start))
            for label in MODES[i:]+MODES[:i]:
                gc.collect()
                rec[label]=execute(label,k,frames)
            batch[k]=rec
        raw.append(batch)
        print('round',i+1,file=sys.stderr,flush=True)
    return dict(units='ms/logical bytes',platform=platform.machine(),python=sys.version,
                methods=MODES,summary=check(raw),raw=raw)
if __name__=='__main__':
    assert __debug__
    print(json.dumps(run(),ensure_ascii=False,indent=1))
