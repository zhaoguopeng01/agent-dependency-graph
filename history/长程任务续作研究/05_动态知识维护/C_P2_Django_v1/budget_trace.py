"""What made it across the boundary? Independent offline measurements, no regeneration."""
from judge import *
def facts(i):
    box=g.read(P/'inputs'/f'T{i}.json')
    archive=sum([g.read(P/'inputs'/f'T{k}.json')['raw']for k in range(1,i+1)],[])
    covered=set()
    for d in box['docs']:
        meta=box['meta'][d['id']]
        for z in re.finditer(r'^L([0-9]+)-([0-9]+)\n',d['text'],re.M):
            covered.update((meta['src'],n)for n in range(int(z[1]),int(z[2])+1))
    # Reference-based sufficient example, never sent to the model. Not a minimality proof.
    witness=[d for d in box['docs'] if d['file'].split('/')[-1]in ('deprecation.txt#1','staticfiles.txt#4','settings.txt#1','settings.txt#2','file.txt#1','storage.txt#1','4.2.txt#1','4.2.5.txt#1','4.2.6.txt#1','5.0.txt#1')]
    raw={d['id']:d for d in archive}
    assert all(k in raw for k,n in covered)
    return dict(archive_files=len(raw),archive_tokens=count(archive),source_tokens=count(box['raw']),view_tokens=count(box['docs']),
        selected_lines=len(covered),view_sources=len({k for k,n in covered}),witness=[d['id']for d in witness],witness_tokens=count(dict(note='',docs=witness)))
def paths(i):
    b=g.read(P/'inputs'/f'T{i}.json')
    roll=g.read(P/f'ratings_{i}.json')['rows']
    catalog={k:v for j in range(1,i+1)for k,v in g.read(P/'inputs'/f'T{j}.json')['meta'].items()}
    results={}
    for row in roll:
        arm=row['arm']
        h=RUN/f'T{i}'/arm
        r=g.read(h/'result.json')
        s=r['state']
        if s is None:
            from residual import residue
            assert i==2 and arm=='B4'
            s,_=residue(arm)
            p=dict(note='',docs=[])
        else:p=s['packet']
        ids=row['ids']
        by_id={v['id']:v for v in s['archive']}
        old=lambda seq:sorted(set(x for x in seq if x.startswith('1'))) if i==2 else []
        historical=old(row['read'])
        view={d['id'] for d in b['docs']}
        if arm=='G0':
            old_used=[k for k in historical if k in row['ids']]
            assert not set(historical)-set(by_id)
        transferred=not row['issue'] or row['issue']in ('over_output','empty')
        charges=r['bills']
        sections={x['part']:x['input']+x['output']for x in charges}
        need=set(row['ids'])
        outside=need-view-set(row['read'])
        # File of old vintage carried forward only by a reference is not an actual reread.
        out=dict(selected=row['ids'],reread=row['read'],outside_current_view_and_read=sorted(outside),old_read=historical,
            old_candidate=old(ids),old_sent=old(ids)if transferred else [],old_used=old(row['used']),
            raw_requested=sorted(x for x in row['asked']if x[1:2]=='F'),
            current_D_requested=sorted(x for x in row['asked']if x in view),
            old_mentioned=old(re.findall(r'\b[12][DF]\d+[a-z]?\b',p['note'])),
            words_old_selected=sum(count(by_id[x]['text'])for x in old(ids)),
            words_old_reread=sum(count(by_id[x]['text'])for x in historical),
            note=count(p['note']),doc_only=count(dict(note='',docs=p['docs'])),over=max(0,row['packet']-16384)if row['packet']is not None else None,
            fees=sections,issued=transferred,ref_example_in_candidate=set(facts(i)['witness'])<=need,
            related_full_and_extract=[k for k in ids if k[1]=='D'and catalog[k]['src']in ids])
        if arm=='G3':
            out.update(prefetch=s['prefetch'],replaced=s['events'][-1]['replaced'],touched=s['events'][-1]['touched'])
            if i==2:
                prior=s['events'][0]['items']
                simple=set().union(*(reference(x) for x in prior))
                out['additional_by_backtracking']=sorted(set(s['prefetch'])-simple)
        if arm=='G0':out.update(engine_selected=s['details']['final']['selected'],relations=len(s['links']),blocks=s['details']['final']['hold'])
        if arm=='B4':
            out['turns']=[{k:v for k,v in entry.items() if k!='after'}for entry in s['changes']]
            out['encoded']=sum(v for k,v in sections.items()if k.startswith('encode'))
        if r['state']is None:out.update(note=None,doc_only=None)
        results[arm]=out
    return results
def main(i,save):
    d=dict(common=facts(i),arms=paths(i))
    stable(P/f'trace_{i}.json',d,save)
    print(i,d['common'])
    for a,v in d['arms'].items():print(a,'fees',v['fees'],'no note',v['doc_only'],'old',v['old_read'],v['old_candidate'],v['old_used'])
if __name__=='__main__':main(int(sys.argv[1]),'--build'in sys.argv)
