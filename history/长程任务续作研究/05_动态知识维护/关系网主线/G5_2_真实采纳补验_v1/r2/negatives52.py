"""Command, bridge and publication controls with synthetic responses only."""
from pathlib import Path
import sys,json,os
from readers import probe
from joint import exercise,verify_reader,audit
from flow52 import new,save,get
from host import check

def evaluate(d):
    seen={}
    for k in 'AD':
        x=get(d/('reader'+k+'.json'))
        verify=verify_reader(x)
        assert verify['approved']==verify['started']==3 and verify['denied']==2
        y=get(d/(k+'.json'));z=verify_reader(y)
        assert z['approved']==z['started']==2 and z['denied']==1
        assert all(not t.get('billing_id') for r in (x,y) for t in r['requests'])
        assert all(not r['failures'] and r['cleanup'] for r in (x,y))
        assert all(any(a['id']==b and a['method']=='item/completed' and a['kind']=='commandExecution' and a['exit']==0
                          for a in r['rpc']) for r in (x,y) for b in [v['id'] for v in r['reader']['commands'] if v['approved']])
        assert all(b['id'] not in {w['id'] for w in r['rpc'] if w['kind']=='commandExecution' and w['method']=='item/started'}
             for r in (x,y) for b in r['reader']['commands'] if b['denied'])
        seen[k]={s:z[s]+verify[s] for s in ('approved','denied','started')}
    return dict(control=audit(d),commands=seen,model_calls=0)
def main(stage,label):
    d=new(label)
    for k in 'AD':
        save(d,'reader'+k,probe(stage,k));print(k,'reader complete',flush=True)
        save(d,k,exercise(stage,k));print(k,'joint complete',flush=True)
    report=evaluate(d);save(d,'audit',report);print(report['commands'])
