"""After unmasking only. Compare actual raw exposure with R retrieval holding each prior history constant."""
from paged_s import *
from access_s import TRACK,public
from photometry_s import truth,locate
def pulled(lines,k,i):return k in lines and (lines[k] is None or i in lines[k])
def section(q):
    if not q:return ''
    if '自动提取的持续登记' not in q:return ''
    return q.split('自动提取的持续登记',1)[1].split('\n原件（节选',1)[0]
def rows_seen(d):
    return {i:[k for k,v in d.items() if any(j['candidate_exact'] for j in locate(v,x))]
      for i,x in truth(6).items() if x['scope']}
def inspect(t,m):
    assert (P/f'judge/B{(t+1)//2}/comparison.json').exists()
    raw,new,day=sources(t);h=history(t,m)
    z,scope,gap=cover(t,raw,new,day,h,read(P/'archive/brief.json')['task'])
    q=read(stage(t)/m/'handoff.json')
    assert gap==q.get('gap',[])
    opening,chosen=scope.direct()
    if m=='R':assert opening==q['active'] and chosen==q['shown']
    previous,work=recent(h)
    prior=public(work)
    x={'real':q['shown'],'direct':chosen}
    audit={}
    for mode,shown in x.items():
        seen=[]
        for k,ns in TRACK[t].items():
            for i in ns:
                if not z.db[k]['body'].splitlines()[i-1].strip():continue
                if pulled(shown,k,i):seen.append(f'{k}:{i}')
        audit[mode]=seen
    out=dict(t=t,m=m,prior=previous,active=q['initial_tokens'],direct=tokens(opening),
        same_prior_files_complete_in_both=bool(work) and all(v in opening and v in q['active'] for v in work.values()),
        real_lines=audit['real'],direct_lines=audit['direct'],lost=sorted(set(audit['real'])-set(audit['direct'])),
        gained=sorted(set(audit['direct'])-set(audit['real'])),direct_original_selection=chosen)
    if t==6:
        layers={'latest_public':prior,'latest_internal':work.get('notes.md',''),
             'earlier_files':'\n'.join(public(fs) for j,fs in h.items() if j!=previous),
             'real_register':section(q['active']),'real_raw':z.render(q['shown']),'direct_raw':z.render(chosen)}
        out['measured_candidates']=rows_seen(layers)
        out['material_hashes']={k:sha(s) for k,s in layers.items()}
        # The direct material has to carry actual lines, not references among unrelated text.
        out['exact_old']={k:[i for i in (12,13,14,15) if pulled(shown,'36328',i)] for k,shown in x.items()}
        out['exact_correction']={k:pulled(shown,'36402',9) for k,shown in x.items()}
        out['exact_new']={k:[i for i in (13,14,15,16) if pulled(shown,'36402',i)] for k,shown in x.items()}
    return out
if __name__=='__main__':
    n=int(sys.argv[2]);assert sys.argv[1] in ('show','save','inspect')
    allviews=[inspect(t,m) for t in range(1,2*n+1) for m in ARMS]
    if sys.argv[1]!='show':
        assert n==3
        check(P/'method/same_history.json',allviews,sys.argv[1]=='save')
    for d in allviews:
        if d['m']=='G' or d['t']==6:
            print(d['t'],d['m'],d['active'],d['direct'],len(d['real_lines']),len(d['direct_lines']),d['lost'][:6],d['gained'][:6],d.get('exact_old'))
