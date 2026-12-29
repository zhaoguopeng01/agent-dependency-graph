"""Incremental version links and historical citation lookup. No model or acceptance data."""
import sys,re,json,copy
from pathlib import Path
X=Path(__file__).resolve().parent
I=X.parent/'C_P2_Django_identity_v1'
sys.path.insert(0,str(I))
from check import g,t,v,O,signed,snapshots,Index,visible,payload,require,stamp,digest
import g3,adapters
def parents():
    d=signed()
    d[I.name]=[t.sealed(I),t.sha(I/'SHA256SUMS')]
    return d
def parent(n):
    return g.read(t.V2/f'runs/T{n-1}/G3/result.json')['state']
def pieces(d):
    return [d['text']] if d['id'][1]=='F' else re.split(r'^L\d+-\d+\n',d['text'],flags=re.M)[1:]
def plain(d):
    return '\n'.join(s.rstrip('\n') for s in pieces(d))
def families(data):
    # Version-specific nodes remain separate even if the underlying bytes are the same.
    nodes={};edges=[];previous={}
    repo=data[0][2]['repository']
    for j,b,m,root in data:
        assert m['repository']==repo and m['stage']=='T'+str(j)
        now={}
        for entry in b['raw']:
            uid=entry['id'];md=b['meta'][uid]
            loc=md['loc'];assert loc not in now
            match=re.fullmatch(r'docs/releases/(\d+\.\d+(?:\.\d+)?)\.txt',loc)
            node=dict(period=j,snapshot=m['tag'],commit=m['commit'],path=loc,digest=digest(entry['text'].encode()),
                source=uid,source_date=md['date'],subject=match[1]if match else m['tag'],
                kind='release' if match else 'manual')
            nodes[uid]=node;now[loc]=uid
            if loc in previous:
                prior=previous[loc];before=nodes[prior]
                edges.append(dict(before=prior,after=uid,loc=loc,at=j,
                    changed=before['digest']!=node['digest'],same_subject=before['subject']==node['subject']))
        assert previous.keys()<=now.keys()
        previous=now
    return dict(repository=repo,nodes=nodes,edges=edges)
def extract(n,data):
    assert n==len(data) and n in (2,3)
    tree=families(data)
    old=parent(n)
    prior=[d for _,b,_,_ in data[:-1]for d in b['raw']+b['docs']]
    assert old['archive']==prior and len(old['events'])==n-1
    b=data[-1][1];meta={uid:m for _,a,_,_ in data for uid,m in a['meta'].items()}
    past={x['id']:x for x in prior}
    docs={b['meta'][d['id']]['loc']:d for d in b['raw']}
    paths={x['loc']for x in tree['edges']if x['at']==n and x['changed']}
    prev=set(x['id']for x in old['packet']['docs'])
    assert prev==set().union(*(v.reference(x)for x in old['events'][-1]['items']))
    bykey,reverse=g3.link_view(old['events'],prior)
    ever=set(reverse)
    assert prev<=ever<=past.keys()
    def trace(trigger):
        touched=set().union(*(reverse[u]for u in trigger))
        traced=set().union(*(bykey[key]for key in touched))
        assert trigger<=traced<=ever
        return dict(trigger=sorted(trigger),touched=sorted(touched),direct_extra=sorted(trigger-prev),
             extra=sorted(traced-prev),only_by_item=sorted(traced-trigger-prev),missed_history=sorted(ever-prev-traced))
    changed={uid for uid in ever if meta[uid]['loc'] in paths}
    base=trace(changed)
    # Diagnostic only. Text presence cannot certify the applicability of an earlier rule.
    altered={uid for uid in changed if not all(p.rstrip('\n') in docs[meta[uid]['loc']]['text'] for p in pieces(past[uid]))}
    fine=trace(altered)
    lookup={d['id']:d for d in b['docs']};lookup.update({u:past[u] for u in prev})
    extra=[]
    for u in base['extra']:
        src=meta[u]['src'];family=tree['nodes'][src]
        extra.append(dict(id=u,subject=family['subject'],snapshot=family['snapshot'],path=family['path'],
            via=sorted(reverse[u]&set(base['touched'])),tokens=t.count(past[u]),
            exact_text_ignoring_headers=sorted(k for k,z in lookup.items()if plain(z)==plain(past[u])),
            all_blocks_remain_in_new_file=u not in altered))
    return dict(period=n,previous=sorted(prev),ever=sorted(ever),changed_paths=sorted(paths),
        touched=base['touched'],extra=base['extra'],full=base,block_diagnostic=fine,extra_records=extra,
        no_cross_version_alias=all(k[0]==v0[0]for k,v0 in Index.from_verified(data).aliases.items()))
def compute():
    data=snapshots()
    return {f'T{n}':extract(n,data[:n])for n in (2,3)}
def output(which,plan):
    return dict(U=[],P=plan['full']['direct_extra'],G=plan['full']['extra'])[which]
if __name__=='__main__':
    assert __debug__
    d=compute()
    for p,r in d.items():print(p,len(r['previous']),len(r['changed_paths']),r['full'],r['block_diagnostic'])
    if '--build'in sys.argv:
        t.stable(X/'audit/paths.json',families(snapshots()),True)
        t.stable(X/'audit/links.json',d,True)
