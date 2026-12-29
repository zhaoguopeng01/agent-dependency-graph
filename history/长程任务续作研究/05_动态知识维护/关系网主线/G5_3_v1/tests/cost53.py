"""Frozen original answers. Independent proxy costs on a fixed, non-agent schedule."""
import sys,contextlib,statistics,os
from pathlib import Path
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H),str(H/'tests')]
from harness53 import *
from inherit53 import VERSION,save
from scenarios import typedview
from unittest.mock import patch
from collections import Counter
import g53

# add a fixed one-read/one-submit schedule; one final acknowledgement
CASES={'tag':'runA1','plugin':'run1_a'}
MODES=('old_full','old_once','old_list_basis_full','current_once','strict_next','strict_cold','new_cold','new_next')

def old_citations(raw,phase,required,policy,optional,universe):
    return classify_original(raw,phase,required,{},optional,universe)
classify_original=g53.classify
def experiment(track,mode):
    seq=old(CASES[track])
    provider=not mode.startswith('old_')
    # This ablation holds every other layer of the new channel fixed.
    # Verify each outcome against a true run through G5.2 below.
    manager=patch('g53.classify',old_citations) if mode.startswith('strict_') else contextlib.nullcontext()
    with manager, session(track,modern=provider) as s:
        counts=Counter()
        prev=None;seen={};periods=[];eligible=[]
        def request():
            # Count all prior tool calls and outputs every time they would be visible.
            # Use the archived renderer for the single live G index.
            s.request()
            counts.update(foreground=1,replayed=length(s.output),
                          index=len(typedview(s.last_index).encode()),
                          descriptor=length(s.hooks['g_evidence'][0]))
        for i,row in enumerate(seq,1):
            if mode.endswith('_cold'):
                # Diagnostic: disable the shortcut, keep all serialized history in
                # the cost model. No benefit attributed to hypothetical compression.
                s.operator.window.clear()
            request();before=len(s.events)
            if mode.endswith(('_next','_cold')):
                out=s.step()
                prev=merge(out,prev);seen=prev[1]
                if out['state']=='verified':eligible.append(i)
                if mode.endswith('_cold'):assert out['base'] is None
                else:assert out['base']==(i-1 or None)
            else:
                if mode=='old_list_basis_full':
                    s.step('list');s.step('basis')
                once=mode.endswith('_once') and i!=1
                out=s.call('read_public',dict(files=[] if once else ['*']))
                seen=({HIST:seen[HIST]} if once else {})|out['material']
                if s.r['next_consumer'][-1]['usable']:eligible.append(i)
            assert seen==public(track,i)
            window=s.events[before:]
            n_body=sum(len(x.encode()) for x in out['material'].values())
            n_out=sum(e['bytes'] for e in window)
            counts.update(reads=len(window),text=n_body,originals=len(out['material']),reply=n_out,
                         exchange=sum(e['wire'] for e in window))
            periods.append(dict(t=i,reply=n_out,body=n_body,paths=sorted(out['material']),
                 prior=out.get('state'),reconstructed=fp(seen)))
            request();s.advance(row)
        s.index();request()
        assert counts['foreground']==len(seq)*2+1
        assert s.r['records']==seq
        counts['visible_components']=counts['replayed']+counts['index']+counts['descriptor']
        # storage is local. Do not sum it with wire sizes or times.
        store=s.r['storage'][-1]
        scans=Counter()
        for event in s.r['scans']:scans.update(event['meter'])
        maintenance=dict(scans=len(s.r['scans']),publishes=len(s.r['published']),
                    original_loads=scans['body_reads'],original_bytes=scans['read_bytes'],
                    commits=len(s.r['storage']),archive=dict(store['counts']),
                    graph_logical=store['logical'],database=store['disk'])
        timing={k:sum(x['elapsed_ns'] for x in s.r[k]) for k in ('storage','scans','admissions','registered')}
        timing.update(view=sum(v['elapsed_ns'] for v in s.r.get('v4r3',{}).get('views',[])))
        return dict(track=track,mode=mode,counts=dict(counts),periods=periods,prior=eligible,
             admissions=[e['accepted'] for e in s.r['admissions']],maintenance=maintenance),timing

def flat(t):
    # Publication differencing without a graph or admission decision. Lower bound:
    # assume a retained, independently authenticated base and zero lookup cost.
    # Count both raw change data and the same neutral source envelope.
    prev={};known={};sizes=Counter()
    for i in range(1,len(frames(t))+1):
        m=public(t,i)
        diff={k:v for k,v in sorted(m.items()) if prev.get(k)!=v}
        out=dict(revision=i,base=i-1 or None,material=diff)
        removed=sorted(prev.keys()-m.keys())
        if removed:out['removed']=removed
        for k in removed:del known[k]
        known.update(diff);assert known==m
        sizes.update(reads=1,reply=length(out),originals=len(diff),text=sum(len(x.encode()) for x in diff.values()))
        prev=m
    return dict(sizes)

def test():
    table={};signatures={}
    for t in CASES:
        grid={m:experiment(t,m)[0] for m in MODES}
        prior=grid['old_full']['admissions']
        for m,r in grid.items():
            expected=prior if m.startswith(('strict_','old_')) else [True]*len(prior)
            assert r['admissions']==expected
            if m.startswith('strict_'):assert r['prior']==grid['old_full']['prior']
        v=grid['new_next']['counts'];bound=flat(t)
        assert grid['new_next']['prior']==[2]
        assert v['text']==bound['text'] and v['originals']==bound['originals']
        assert v['reads']==grid['old_once']['counts']['reads']
        assert v['originals']<grid['old_once']['counts']['originals']
        assert v['text']<grid['old_once']['counts']['text']
        table[t]=dict(flat=bound,profiles=grid)
    return dict(version=VERSION,modes=list(MODES),cost=table)
def timings(n):
    import random
    sets=[(t,k) for t in CASES for k in ('old_once','new_cold','new_next','current_once')]
    rng=random.Random(53)
    data={}
    for i in range(n+1):
        rng.shuffle(sets)
        for t,k in sets:
            _,rec=experiment(t,k)
            if i:data.setdefault(t+'/'+k,[]).append(rec)
    return dict(trials=n,seed=53,timings=data,medians_ns={m:{k:statistics.median(x[k] for x in v)
            for k in v[0]} for m,v in data.items()})
if __name__=='__main__':
    if sys.argv[1:]==['--timing']:
        result=timings(7)
        save(H/'evidence/timings.json',result)
        print(result['medians_ns'])
    else:
        result=test()
        path=H/'evidence/cost.json'
        if sys.argv[1:]==['--record']:save(path,result)
        if path.exists():assert result==read(path)
        for t,table in result['cost'].items():
            print(t,table['flat'])
            for m,d in table['profiles'].items():
                print(m,[d['counts'][k] for k in ('reads','originals','text','reply','exchange','visible_components')],d['maintenance']['graph_logical'])

