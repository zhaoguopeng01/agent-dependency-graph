"""A: frozen-prefix material comparisons. B: propagate the same accepted
extractions, never implying they were generated from new, smaller prompts."""
from lifecycle9 import *
from controls9 import generic
from collections import Counter

def summarize(x):
    return {k:v for k,v in x.items() if k not in {'packet','coverage','versions'}}|dict(sha=sha(x['packet']),tokens=tokens(x['packet']))

def collect():
    chain=Graph9();rows=[];packets=[]
    for t in range(1,7):
        g,d=historical(t);z,a,gap=desk(t)
        p=plan(a,g)
        no_graph=plan(a,g,graph=False)
        # Old outcomes and historical calls only enter after routing.
        changes,access=accepted(t)
        oldhand=read(stage(t)/'G/handoff.json')
        reports=table(t,'G')['model']
        old_calls=[c for c in reports if c['role']=='extract']
        old_requests=[read(stage(t)/'calls'/c['key']/'request.json')['messages'][0]['content'] for c in old_calls]
        pre=read(stage(t-1)/'G/state.json')['table'] if t>1 else {}
        previous={r['key'] for r in changes['changes']} & pre.keys()
        old=fmt([[r[s] for s in ('key','state','scope','text','use','evidence')] for _,r in sorted(pre.items())])
        require(all(old in text for text in old_requests),'wrong historical table')
        # Explicit loss measurement. The old model may have read data unseen by new router.
        def absent(sid,ns):
            offered=p['sources'].get(sid,[])
            if offered is None:return []
            return sorted(set(ns)-set(offered))
        misses={}
        for r in changes['changes']:
            pins,err=anchors(r['evidence'],z)
            delta={i:lo for i,ns in pins.items() if (lo:=absent(i,ns))}
            if delta:misses[r['key']]=delta
        downstream=g.affected(a.links,p['hits'])-set(p['hits'])
        data=dict(t=t,downstream=sorted(downstream),valid_extra=sorted(k for k in downstream if g.table[k]['state']=='valid'),prior=len(pre),hits=p['hits'],selected=p['keys'],frontier=p['frontier'],target=sorted(previous),
                  lost_keys=sorted(previous-set(p['keys'])),old_pages=len(old_requests),
                  old_input=sum(tokens(text) for text in old_requests),
                  prior_occurrences=len(pre)*len(old_requests),
                  planned_input=tokens(p['tasks'][0]),flat_input=tokens(no_graph['tasks'][0]),
                  omitted=p['omitted'],partial=p['partial'],not_preloaded=misses,
                  changed_proposals=len(changes['changes']),gap=len(gap))
        # Same old evidence access, new version/line check. Logged, not folded into inference spend.
        up,rec=ingest(chain,z,changes,access)
        cold=Graph9.restore(chain.snapshot())
        require(cold.table==chain.table and cold.rules==chain.rules,'restore')
        data.update(locations=rec,chain=dict(state=Counter(r['state'] for r in chain.table.values()),evaluated=up['evaluated'],
            snapshot_bytes=len(fmt(chain.snapshot()).encode()),effective=len(chain.table),
            pending=chain.pending.copy(),saved_claim_uses=sum(p['key'][1].startswith('use:') for e in chain.net.trace for p in e['patch'])))
        g_after,_=historical(t+1)
        changed=oldhand['review']['changed']
        systems={}
        direct,shown=a.direct()
        systems['domain']=dict(packet=direct,shown=shown)
        systems['generic']=generic(a)
        if oldhand['opening']:
            systems['old']=dict(packet=oldhand['active'],shown=oldhand['shown'])
            systems['no_groups']=d.query(a,g_after.table,{},changed,a.words)
            instant={c['key'].strip():c['requires'] for c in changes['changes']}
            systems['current_only']=d.query(a,g_after.table,instant,changed,a.words)
            systems['fixed']=d.query(a,g_after.table,g_after.rules,changed,a.words,resolve=g_after.resolve)
            systems['continued']=handoff(d,a,chain,p,up,False)
        require(all(tokens(v['packet'])<=OPEN for v in systems.values()),'budget')
        for name,x in systems.items():
            if name=='old':continue
            for i,ns in x['shown'].items():
                lines=z.db[i]['body'].splitlines()
                require(any(re.search(r'\w',lines[n-1]) for n in (ns or range(1,len(lines)+1))),'blank excerpt')
        data['packets']={k:summarize(v) for k,v in systems.items()}
        rows.append(data);packets.append(systems)
    return rows,packets
def audit(rows,packets):
    # Read labels only when all six time-limited outputs are fixed.
    from access_s import TRACK
    covers=Counter();missing={};lost={}
    for t,systems in enumerate(packets,1):
        if t<3:continue
        z,_,_=desk(t)
        target={(i,n) for i,seq in TRACK[t].items() for n in seq}
        got={}
        for name,x in systems.items():
            shown=x['shown']
            got[name]={(i,n) for i,n in target if i in shown and (shown[i] is None or n in shown[i])}
            require(all(f'{n}|'+z.db[i]['body'].splitlines()[n-1] in x['packet'] for i,n in got[name]),'display mismatch')
            covers[name]+=len(got[name])
            missing[t,name]=sorted(target-got[name])
        lost[t]=sorted(got['old']-got['fixed'])
        rows[t-1]['tracked']={k:len(s) for k,s in got.items()}
        rows[t-1]['missing_lines']={k:missing[t,k] for k in got}
        rows[t-1]['lost_fixed']=lost[t]
        rows[t-1]['lost_continued']=sorted(got['old']-got['continued'])
    old=sum(r['prior_occurrences'] for r in rows)
    equal=sum(len(r['selected'])*r['old_pages'] for r in rows)
    base=sum(r['old_input'] for r in rows)
    proposed=sum(r['planned_input']*r['old_pages'] for r in rows)
    summary=dict(accepted=sum(r['changed_proposals'] for r in rows),target=sum(len(r['target']) for r in rows),
            lost=sum(len(r['lost_keys']) for r in rows),old_appearances=old,matched_page_appearances=equal,
            old_input=base,equal_page_base_estimate=proposed,coverage=covers,
            missed_proposal_anchors=sum(len(r['not_preloaded']) for r in rows),lost_original=sum(map(len,lost.values())),
            rechecks=sum(x['read'] for r in rows for x in r['locations']['checks']),
            local=sum(r['locations']['local_tokens'] for r in rows),full=sum(r['locations']['full_tokens'] for r in rows))
    return dict(summary=summary,rows=rows)
if __name__=='__main__':
    obj=audit(*collect())
    print(fmt(obj))
