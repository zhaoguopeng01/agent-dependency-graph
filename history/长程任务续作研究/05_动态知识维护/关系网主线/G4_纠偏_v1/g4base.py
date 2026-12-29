"""Only the frozen parent and this development run are addressable from here."""
from pathlib import Path
import os, json, sys, hashlib
ROOT=Path(__file__).resolve().parent
G=ROOT.parent
D=G.parent
T=G/'G4_T01_v1'
H=G/'G4_集成_v1'
sys.path[:0]=[str(T),str(H)]
import study as parent
from core import Network
from relations import validate,anchor, FIELD,TOTAL
from study import tr,B,sha,read,put,count,fmt,digest
assert __debug__ and parent.P==T and Network is parent.domain.Network
def old():
    snap=read(G/'登记快照_v3.json')
    assert snap['开发候选']=='G4-rc2'
    for k,v in snap['核对'].items():assert digest(G/k)==v,k
    for path in (T,H):
        for x in (path/'SHA256SUMS').read_text().splitlines():
            h,p=x.split('  ',1);assert digest(path/p)==h,p
    return {x.name:digest(x/'SHA256SUMS') for x in (H,T)}
def t01():
    h=read(T/'runs/ABC/hold.json')
    assert digest(T/'runs/ABC/hold.json')==read(T/'gate.json')['holds']['ABC']
    v=h['packet']['原稿依赖复核']['已核对位置']
    for z in v:assert validate(z,read(T/'visible.json')['work'])
    return h,v
def baseline():
    seals=old()
    h,v=t01()
    risk=[dict(line=i['line'],label=i['verdict'],phrase=i['quote'],field=i['field'],conflict=j['field'])
      for i in v for j in v if i['line']==j['line'] and i['file']==j['file']
      and i['verdict']=='原义仍成立' and j['verdict']=='复核修订' and j['quote'] in i['quote']]
    assert len(risk)==1 and risk[0]['field']=='待核'
    return dict(parent=seals,cooccurrence=risk,clauses=len(v),packet=count(h['packet']),
     acted_badly=0,role='scope overlap only, not a delivery failure',
     representable=list(FIELD+TOTAL),input_files=[parent.R,parent.N])
if __name__=='__main__':
    x=baseline()
    put(ROOT/'baseline/rc2.json',x)
    print(x)
