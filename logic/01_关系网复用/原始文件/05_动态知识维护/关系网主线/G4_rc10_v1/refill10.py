"""Credit only current and previous pages. Complete the whole premise closure
or leave the proposal pending. Expanded sources still require semantic review.
"""
from base10 import *
from state_s import anchors
from collections import defaultdict

def replenish(s,page,changes,limit=4096,*,peers=()):
    require(type(limit) is int and limit>=0 and type(page) is int and 1<=page<=len(s.views),'invalid request')
    view=s.views[page-1]
    selected={};extra=defaultdict(set);bad=[];pending=[];items=[]
    batch={r['key'].strip():r for r in peers}
    require(len(batch)==len(peers) and '' not in batch,'duplicate peer')
    for c in changes:
        k=c['key'].strip()
        require(k and (k not in batch or c==batch[k]),'proposal conflict')
        visiting=set();done=set();missing=defaultdict(set);prior=set();additional=set();errors=[]
        def evidence(refs):
            pins,problems=anchors(refs,s.z)
            if not pins or problems:errors.append('bad anchor')
            for i,ns in pins.items():
                if i not in s.sources:
                    errors.append(i);continue
                s.check(i)
                if s.sources[i] is not None and not set(ns)<=set(s.sources[i]):
                    errors.append(i);continue
                shown=view['sources'].get(i,[])
                if shown is not None:missing[i].update(set(ns)-set(shown))
        def walk(x):
            if x in visiting:
                errors.append('cycle');return
            if x in done:return
            visiting.add(x)
            r=c if x==k else batch.get(x)
            if not r and x not in s.rows:errors.append(x)
            if r:
                evidence(r.get('evidence',[]))
                if x!=k:additional.add(x)
                for group in r.get('requires',[]):
                    for y in group:walk(y)
            if x in s.rows:
                old=s.rows[x]
                if x not in view['keys']:prior.add(x)
                evidence(old[5])
                for group in old[6]:
                    for y in group:walk(y)
            visiting.remove(x);done.add(x)
        walk(k)
        if errors:bad.append(k)
        missing={i:ns for i,ns in missing.items() if ns}
        if prior or additional or missing or errors:
            pending.append(k)
            selected.update({key:s.rows[key] for key in prior})
            selected.update({('peer',key):batch[key] for key in additional})
            for i,ns in missing.items():extra[i].update(ns)
        items.append([k,sorted(prior),sorted(additional),sorted(errors)])
    request={i:sorted(ns) for i,ns in sorted(extra.items())}
    rows=[selected[k] for k in sorted(k for k in selected if isinstance(k,str))]
    current=[selected[k] for k in sorted(k for k in selected if isinstance(k,tuple))]
    page_digest=fp([s.stamp,s.parts,page,view])
    body=''
    if rows or current or request:
        body='补查 '+page_digest[:16]+' '+fmt([request,[r[0] for r in rows],[c['key'] for c in current]])+'\n'
        if rows:body+='旧登记 '+fmt(rows)+'\n'
        if current:body+='同批待核 '+fmt(current)+'\n'
        body+=s.z.render(request)
    n=tokens(body); ok=n<=limit
    return dict(text=body if ok else '',needed=n,tokens=n if ok else 0,over=not ok,
        invalid=sorted(set(bad)),pending=sorted(set(pending+bad)),page_id=page_digest,
        receipt=fp([page_digest,changes,body,ok,items]),can_authorize=False,items=items,
        missing=request,prior=[r[0] for r in rows],peers=[r['key'] for r in current])
