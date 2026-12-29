"""Passive controller-side before/after observations on an extra replay.
The observer never supplies a value or decision to the graph.
"""
from pathlib import Path
import sys,json,os,re
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'r2'),str(H/'lab'),str(H/'repair'),str(H)]
from runtime52 import LinkedChannel,VERSION
from channel import serial
from lineage import fp,key
from host import clock,Lab,tracepoint
from entry import code,sha
from flow52 import save,get,new
import chain52 as runner
from unittest.mock import patch

def sources():return {**code(),'repair/witness52.py':sha(Path(__file__))}
class Observed(LinkedChannel):
    def capture_state(self,name):
        g=self.g;k=key(name);row=g.x['actions'][k];review=g.x['reviews'].get(row.get('review'),{})
        return dict(target=row['head'],facts=fp(g._heads),record=fp(row),receipt=review.get('head'),
              condition=g.draft_state(row),holds=sorted(row['dirty']),
              outstanding=[e['review'] for e in row.get('work',[]) if e['binding']=='review'],
              checked=len(self.r.get('trusted_reviews',[])),active_tickets=len(g._ephemeral))
    @serial
    def confirm(self,name,actor,reason,claim,groups,*,owner_spans=None,revision=None,depends=(),reject=None):
        now=clock()
        row=dict(when=now,thread=self.lab.thread,name=name,source_epoch=self.version,actor=fp(actor),
             rationale=fp(reason),body=fp(claim),revision=revision,premises=list(depends),
             spans=[{k:z[k] for k in ('path','head','lo','hi')} for z in owner_spans],groups=groups,
             before=self.capture_state(name))
        try:
            # The candidate's original implementation runs once, unchanged,
            # on its original serialized writer, including the negative cases.
            result=LinkedChannel.confirm.__wrapped__(self,name,actor,reason,claim,groups,owner_spans=owner_spans,
                      revision=revision,depends=depends,reject=reject)
            row.update(decision='confirmed',confirmation=result)
            return result
        except ValueError as err:
            msg=str(err)
            row.update(decision='rejected',reason=msg if msg in
              ('missing explicit dependency or obsolete passage','outstanding unexamined amendment') else fp(msg))
            raise
        finally:
            row.update(after=self.capture_state(name),finished=clock())
            self.r.setdefault('observed_review_attempts',[]).append(row)
def audit(r):
    base=runner.audit(r)
    a=r['observed_review_attempts'];ok=[e for e in a if e['decision']=='confirmed']
    assert len(a)==12 and len(ok)==8
    assert len(ok)==len(r['trusted_reviews'])
    for e,x in zip(ok,r['trusted_reviews'],strict=True):
        assert e['confirmation']==x['review'] and e['name']==x['name'] and e['premises']==x['depends']
        assert e['after']['checked']==e['before']['checked']+1 and e['after']['condition']=='verified'
    bad=[]
    for i,e in enumerate(a):
        assert e['revision']==e['before']['target']==e['after']['target']
        assert e['finished']>=e['when'] and (i==0 or a[i-1]['finished']<=e['when'])
        if e['decision']=='confirmed':continue
        assert e['decision']=='rejected' and e['before']==e['after']
        assert e['before']['condition']!='verified'
        nxt=a[i+1]
        assert nxt['before']==e['after'] and nxt['decision']=='confirmed'
        assert all(e[k]==nxt[k] for k in ['thread','name','revision','source_epoch','body'])
        if e['name']==runner.FINAL:
            assert e['reason']=='missing explicit dependency or obsolete passage'
            assert e['premises']==[] and nxt['premises']==e['before']['outstanding'] and len(nxt['premises'])==1
            assert e['spans']==nxt['spans']
        else:
            assert e['name']==runner.OTHER_FILE and e['reason']=='outstanding unexamined amendment'
            assert [s['path'] for s in e['spans']]==['库房.md'] and [s['path'] for s in nxt['spans']]==['库房.md',runner.ORDER]
            assert e['before']['condition']=='changed' and e['before']['receipt']!=nxt['after']['receipt']
        bad.append(dict(attempt=i+1,reason=e['reason'],retry=i+2,head=e['revision']))
    assert len(bad)==4 and len({e['head'] for e in bad})==4
    assert sum(e['name']==runner.FINAL and e['decision']=='rejected' for e in a)==3
    return dict(base=base,observations=len(a),denials=bad,confirmed=len(ok))
def main(stage,label):
    assert __debug__
    d=new(label)
    start=sources();save(d,'observed_pins',start)
    l=Lab(stage,'D',label='Dobserved')
    try:
        with patch.object(runner,'attach',Observed):
            r=runner.chain(l)
        save(d,'D',r)
        summary=audit(get(d/'D.json'));assert sources()==start
        save(d,'audit',summary);print(summary['observations'],len(summary['denials']),summary['confirmed'])
    except Exception as e:
        save(d,'failure',dict(kind=type(e).__name__,stack=tracepoint(e),errors=l.r.get('failures',[])))
        print(type(e).__name__,tracepoint(e));raise
if __name__=='__main__':main(*sys.argv[1:])
