"""Audit same-edition D/F content, cross-edition paths, and old evidence transfers. Descriptive only."""
from t3_run import *
def rows():
    last={};out={}
    for j,b in enumerate(originals(),1):
        m=b['meta']
        refs={m[d['id']]['loc']:d for d in b['raw']}
        assert len(refs)==len(b['raw'])
        pairs={};partial=[];cross=[];changed=[];reprint=[]
        for loc,entry in refs.items():
            if loc in last:
                (reprint if entry['text']==last[loc]['text'] else changed).append(loc)
        for d in b['docs']:
            uid=d['id'];z=m[uid]
            loc=z['loc'];src=refs[loc];raw=src['text']
            assert z['src']==src['id'] and m[src['id']]['tag']==z['tag'] and uid[0]==src['id'][0]==str(j)
            if d['text']=='L1-'+str(len(raw.splitlines()))+'\n'+raw:
                pairs[uid]=src['id']
            else:partial.append(uid)
            if loc in last:cross.append(uid)
        out['T'+str(j)]=dict(F=len(refs),D=len(b['docs']),full_span=pairs,other=partial,
           new_paths=sorted(set(refs)-set(last)),same_path_identical=reprint,same_path_changed=changed,docs_with_old_path=cross)
        last=refs
    return out

def movement():
    out={}
    for a in ARMS:
        rr=[g.read((V2 if j<3 else ROOT)/f'runs/T{j}/{a}/result.json') for j in (1,2,3)]
        def sent(r):return set(r['final']['ids']) if r['answer'] else set()
        def cites(r):return {ref for z in (r['answer'] or {}).get('sources',[]) for ref in z['refs']}
        t,u,w=rr
        q=g.read(RUN/f'T3/{a}/maintain/request.json')['messages'][0]['content'] if (RUN/f'T3/{a}/maintain/request.json').exists() else ''
        old=sent(w)&{d['id'] for d in u['state']['archive']}
        seen=set((w['state']or{}).get('reread',[]))
        only=sent(t)-sent(u)
        out[a]=dict(T1_packet_not_in_T2=sorted(only),from_that_in_T3=sorted(only&sent(w)),
                    T3_old_sent=sorted(old),T3_old_cited=sorted(old&cites(w)),
                    old_tracking={k:dict(sent_T1=k in sent(t),sent_T2=k in sent(u),cited_T2=k in cites(u),
                    id_in_maintain_prompt=k in q,loaded_again=k in seen,reported_used=k in w['answer']['used'],
                    cited_T3=k in cites(w)) for k in sorted(old)})
    return out

if __name__=='__main__':
    assert __debug__
    result=dict(corpus=rows(),previous_transfers=movement())
    stable(ROOT/'lineage3.json',result,'--build' in sys.argv)
    print({k:(len(v['full_span']),v['D'],len(v['same_path_changed']),len(v['same_path_identical']))for k,v in result['corpus'].items()})
