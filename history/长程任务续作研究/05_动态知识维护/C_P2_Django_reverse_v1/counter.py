"""After selection, test whether the other group's visible records support exactly that proposal. No model call."""
from execute import *
import statistics
def fixed(choice_arm,supply_arm):
    b=t.originals()[2];prior=parent(3)
    selected=g.read(folder(choice_arm)/'result.json')
    supplied=g.read(folder(supply_arm)/'selection.json')
    assert supplied['stages']==['maintain'] and not selected['reselection']
    choice=selected['first_selection']
    assert not choice['read']
    matched=[]
    idx=Index.from_verified(snapshots())
    def apply(part,base,schema):
        assert part=='maintain'
        actual=g.read(folder(supply_arm)/'maintain/request.json')['messages'][0]['content']
        assert actual.endswith(base)
        canonical,proof=idx.resolve(choice,visible(payload(base)))
        assert proof['may_compile']and not proof['blocks']
        matched.append(proof)
        return canonical
    extra=output(supply_arm,compute()['T3'])
    with patch.object(adapters,'network',source(extra)):
        state=t.native('G3',b,prior,apply)
    pkt=state['packet']
    writer=model_request(v.WRITER+'\n'+g.fmt(pkt),v.WRITE)
    # Supply changes, proposal stays fixed. Do not reuse a response to a changed prompt.
    assert pkt==selected['state']['packet'] and not state['fallback']
    assert raw_bytes(writer)==(folder(choice_arm)/'reader/request.json').read_bytes()
    assert state['events']==selected['state']['events']
    return dict(proposal=choice_arm,available_inputs=supply_arm,real_call=False,
        seen=len(matched[0]['seen']),normalized_edits=len(matched[0]['edits']),unresolved=matched[0]['blocks'],
        packet_identical=True,reader_bytes_identical=True,reader_sha=t.h(writer),
        packet_tokens=t.cost(pkt),claim='conditional on a fixed selection, not a model response under changed inputs')
def local_cost():
    # Isolate only the source linkage and reverse lookup; exclude reading JSON from disk and model inference.
    data=snapshots();prev=parent(3)
    old_meta={k:e for _,b,_,_ in data[:-1]for k,e in b['meta'].items()}
    def union():
        return set().union(*(v.reference(x)for x in prev['events'][-1]['items']))
    def inputs():
        tree=families(data)
        locations={x['loc']for x in tree['edges']if x['at']==3 and x['changed']}
        return locations
    def direct():
        allrefs=set().union(*(v.reference(x)for ev in prev['events']for x in ev['items']))
        modified=inputs()
        return union()|{k for k in allrefs if old_meta[k]['loc']in modified}
    def graph():
        table,index=g3.link_view(prev['events'],prev['archive'])
        modified=inputs()
        touched=set().union(*(index[k] for k in index if old_meta[k]['loc']in modified))
        return union()|set().union(*(table[o] for o in touched))
    assert graph()==direct()==set(compute()['T3']['ever'])
    series={'U':union,'P':direct,'G':graph}
    durations={k:[]for k in series}
    for _ in range(50):
        for k,method in series.items():
            start=time.perf_counter_ns();s=method()
            durations[k].append((time.perf_counter_ns()-start)/1000000)
    stats={k:dict(median_ms=round(statistics.median(vals),6),n=len(vals))for k,vals in durations.items()}
    return dict(bench=stats,source_link_json_bytes=(X/'audit/paths.json').stat().st_size,
        limits='loaded snapshots, includes reconstructing links for P and G, excludes identity check, provider and disk')
if __name__=='__main__':
    assert __debug__
    save='--build'in sys.argv
    with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline')):
        rows=[fixed(a,b)for a,b in [('G','U'),('U','G')]]
    t.stable(X/'audit/conditional.json',rows,save)
    if save and not (X/'audit/bench.json').exists():g.put(X/'audit/bench.json',local_cost())
    print(rows,g.read(X/'audit/bench.json'))
