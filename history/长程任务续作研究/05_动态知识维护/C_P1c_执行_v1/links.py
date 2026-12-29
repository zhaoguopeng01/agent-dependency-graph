"""Post-hoc set accounting, no LLM. Uses only predeclared evidence sets, not as retrieval inputs."""
from checks import *
from g3 import reference, link_view, active_ids

def covers(ids,gold):
    return any(set(eq)<=set(ids) for eq in gold['evidence'])

def render_check(st):
    payload=st['packet']['note']
    refs={d['id']for d in st['packet']['docs']}
    if not payload:return dict(unmentioned=sorted(refs),mixed=[],overlap=[])
    groups=json.loads(payload[payload.index('['):])
    mentioned=set();mixed=[];overlap=[]
    for rule,each,background in groups:
        mentioned.update(rule+background)
        for eq in each:mentioned.update(eq)
    for item in st['events'][-1]['items']:
        ctx=set(item['context'])|(reference(item)-active_ids(st['archive']))
        for eq in item['evidence']:
            if set(eq)&ctx:
                overlap.append(eq)
                if set(eq)-ctx:mixed.append(eq)
    assert mentioned<=refs
    return dict(unmentioned=sorted(refs-mentioned),mixed=mixed,overlap=overlap)

def trace(c,i):
    # Recompute the document sets independently from previous committed state.
    old=g.read(RUN/c['id']/'G3'/str(min(1,i-1))/'out.json')['state']
    cur=g.read(RUN/c['id']/'G3'/str(i)/'out.json')['state']
    prior=old['archive']
    incoming=task(c,i)['docs']
    fresh={d['id']for d in incoming}
    archive=prior+incoming
    assert archive==cur['archive']
    active=active_ids(archive)
    eligible=active_ids(prior)-active
    state=cur['events'][-1]
    assert eligible==set(state['replaced'])
    last=set().union(*(reference(it)for it in old['events'][-1]['items']))
    fixed={d['id']for d in prior if d['role']in ('工作指示','通用规范')}
    simple=((fixed|last)&active)|eligible
    # Remove only reverse traversal, then also remove prior selection.
    hits={row['key']for ev in old['events'] for row in ev['items'] if reference(row)&eligible}
    near={d for ev in old['events']for row in ev['items']if row['key']in hits for d in reference(row)}
    pre=set(cur['prefetch'])
    assert hits==set(state['touched']) and pre==simple|(near&active)
    hand={d['id']for d in cur['packet']['docs']}
    gold=c['gold'][i]
    seen=set(cur['reread'])
    return dict(case=c['id'],time=i,prior=len(prior),all=len(archive),chars=sum(len(d['text']) for d in archive),
                fresh=sorted(fresh),replaced=sorted(eligible),previous=sorted(last),prefetched=sorted(pre),
                added_by_traversal=sorted(pre-simple),additional=sorted(seen-pre),
                unvisited=sorted({d['id']for d in prior}-seen),selected=sorted(hand),
                sufficient={k:covers(s|fresh,gold)for k,s in {
                'fresh':set(),'previous':last,'fixed':fixed,'simple':simple,'prefetch':pre,'reviewed':seen}.items()},
                attached_ok=covers(hand,gold),final_links=state['items'])

def diagnostics(cases):
    records=[trace(c,i) for c in cases for i in (1,2,3)]
    out={}
    for name,rows in [('second',[x for x in records if x['time']==1]),('end',[x for x in records if x['time']>=2])]:
        out[name]=dict(n=len(rows),earlier=sum(x['prior'] for x in rows),
            sufficient={k:sum(x['sufficient'][k] for x in rows)for k in rows[0]['sufficient']},
            files={k:sum(len(x[k])for x in rows) for k in ['prefetched','replaced','added_by_traversal','additional','unvisited']},
            replacement_events=sum(bool(x['replaced'])for x in rows),
            doc_span=[min(x['all']for x in rows),max(x['all']for x in rows)],
            char_span=[min(x['chars']for x in rows),max(x['chars']for x in rows)])
    rendering=[dict(case=c['id'],time=i,**render_check(g.read(RUN/c['id']/'G3'/str(i)/'out.json')['state']))
               for c in cases for i in range(4)]
    return dict(summary=out,entries=records,rendering=rendering)

if __name__=='__main__':
    result=diagnostics(data(1)+data(2))
    g.put(P/'trace.json',result)
    print(result['summary'])
