"""Shadow verification of immutable model outcomes, without rerunning a model."""
from pathlib import Path
from collections import Counter
import sys,tempfile,time,json,hashlib,statistics,os
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from g52 import G52,fmt,fp
from vault52 import Vault52
from watch52 import FileWatch,digest_map
from lab.typed import Run
from baseline52 import V3,get,grades,old

def visible(item):
    return {k:v for k,v in item.items() if k not in ('TASK_QUEUE.md','previous_submissions')}
def replay(case,*,republish=False):
    data=get(V3/'records'/(case+'.json'))
    raw=data['actions']
    track=data['track']
    frames=[visible(x['receipt']['material']) for x in raw if x['tool']=='read_public']
    results=[x['args'] for x in raw if x['tool']=='submit_revision']
    sequence=[x['revision'] for x in data['feed']] if case.endswith('_d') else [min(1+(i+1)//2,len(frames)) for i in range(2*len(frames))]
    assert len(frames)==len(results)
    clock=time.perf_counter_ns;start=clock()
    spans=Counter();rows=[];scans=[];prior={};storage=[];first=0
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t).resolve();root=tmp/'public';root.mkdir()
        g=G52(scope=case);watch=FileWatch(root)
        db=tmp/'store.db'
        with Vault52(db) as vault:
            run=Run(g,track)
            for j,rev in enumerate(sequence):
                if first!=rev:
                    now=clock();src=frames[rev-1]
                    disk={k:v for k,v in src.items() if not (k=='actor.txt' and v=='missing')}
                    for k in prior.keys()-disk.keys():(root/k).unlink()
                    for k,v in disk.items():
                        if republish or prior.get(k)!=v:
                            # Atomic file replacement mirrors v3 publication.
                            tmpfile=tmp/('write-'+k)
                            tmpfile.write_text(v);tmpfile.replace(root/k)
                    prior=disk.copy();first=rev
                    pins=digest_map(disk)
                    spans['publisher']+=clock()-now
                s=watch.sync(g,release=rev,pins=pins)
                spans['watch']+=s['elapsed_ns']
                scans.append(dict(rev=rev,**s));watch.verify(g)
                if len(rows)==rev:continue
                now=clock()
                if 'actor.txt' not in pins and src.get('actor.txt')=='missing':
                    # Explicit absence is a fact about the checked manifest, not a
                    # fabricated file or an inference from an unsuccessful read.
                    assert 'actor.txt' not in g.x['heads']['observer']['files']
                    g.file('manifest/actor.txt',fmt(dict(inventory=fp(pins),present=False)))
                pre=run.sync(src,rev)
                spans['derive']+=clock()-now
                now=clock();packet=run.packet()
                spans['packet']+=clock()-now
                assert all(set(x)=={'source','head','at','field'} for x in packet)
                now=clock();sub=results[rev-1]
                result=run.commit(sub)
                spans['check']+=clock()-now
                available=True
                try:consumed=run.gate.read()
                except ValueError:available=False;consumed=None
                assert available==result['accepted']
                if available:assert consumed=={k:sub[k] for k in ['action','songCount']}
                now=clock();h=vault.commit(g);spans['save']+=clock()-now
                now=clock();g=vault.restore(h);spans['recover']+=clock()-now
                run=Run(g,track);now=clock()
                run.sync(src,rev)
                spans['restart_check']+=clock()-now
                try:after=run.gate.read()
                except ValueError:after=None
                assert consumed==after
                storage.append(dict(logical=vault.size(),disk=db.stat().st_size,cumulative_content=vault.stats['bytes_written']))
                rows.append(dict(phase=rev,stamp=pre['stamp'],input_names=sorted(o['source'] for o in packet),
                           packet=packet,prior_invalidated=pre['invalidated'],steps=pre['steps'],
                           accepted=result['accepted'],available=available,raw_hash=fp(sub),
                           receipt=result['receipt'],recovered=consumed==after,
                           actual=g.x['receipts'][result['receipt']]['raw']))
            assert vault.restore(h,audit=True).checkpoint()==g.checkpoint()
            stats=dict(vault.stats)
    # Independent scoring takes place after every method invocation and after closing the archive.
    total_ns=clock()-start
    for r,(a,c,needed) in zip(rows,grades()[track],strict=True):
        r['missing']=sorted(set(needed)-set(r['input_names']))
        r['correct']=(r['actual']['action']==list(a) and r['actual']['songCount']==c)
        # The old scoring rubric measured coverage, accepting irrelevant citations.
        # Preserve its outcome and audit the new use restriction separately.
        allow=set(needed)|({'003-02.txt'} if track=='tag' else set())
        r['extra']=sorted(set(r['actual']['refs'])-allow)
        r['old_covered']=set(needed)<=set(r['actual']['refs'])
        assert not r['missing'] and r['old_covered']
        assert r['available']==(r['correct'] and not r['extra']),case
        assert r['actual']==results[r['phase']-1]
    return dict(case=case,rows=rows,scans=scans,metrics=dict(watch=watch.stats,storage=storage,
               store=stats,components_ns=spans,total_ns=total_ns),correct=sum(r['correct'] for r in rows),
               rejected=sum(not r['accepted'] for r in rows),input_hash=hashlib.sha256((V3/'records'/(case+'.json')).read_bytes()).hexdigest())
def summary():
    prev=old()
    runs={case:replay(case) for case in ('run1_a','run1_d','run2_d','run2_a','repeat_a','repeat_d')}
    d=[runs[k] for k in ('run1_d','run2_d')]
    assert [v['correct'] for v in runs.values()]==[4,4,3,3,5,3]
    assert [v['rejected'] for v in runs.values()]==[0,0,2,3,0,3]
    assert [(case,z['phase'],z['extra']) for case,v in runs.items() for z in v['rows'] if z['extra']]==[
         ('run2_a',4,['003-01.txt']),('repeat_d',4,['003-01.txt'])]
    reads=sum(v['metrics']['watch']['body_reads'] for v in d)
    hits=sum(len(s['read']) for v in d for s in v['scans'] if not s['changed'])
    assert hits==0 and reads<72
    same=[replay(c,republish=True) for c in ('run1_d','run2_d')]
    assert all(x['rows']==y['rows'] for x,y in zip(d,same))
    matched=sum(x['metrics']['watch']['body_reads'] for x in same)
    full=sum(len(s['read']) for run in same for s in run['scans'] if s['changed'] or s['removed'])
    assert matched==full==sum(n-2 for n in (7,7,7,7,9,9,9,8,9))
    return dict(previous=prev,runs=runs,republished=same,same_publication_body_reads=matched,first_d=dict(body_reads=reads,cache_hit_body_reads=hits,frames=sum(len(z['scans']) for z in d)),
                interpretation='Post-submission replay only; no action was corrected for scoring, no live effects.')
if __name__=='__main__':
    assert __debug__
    print(json.dumps(summary(),indent=1,ensure_ascii=False))

