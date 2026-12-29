"""A separately metered, self-contained *review* read. No model or approval.
Includes pending proposals and retractions. Deduplicate rows and physical lines,
never infer that two different versions of a statement are equivalent."""
from base10 import *
from state_s import anchors
from guard10 import explicit_notices
from collections import defaultdict
from copy import deepcopy

def review_packet(network,s,pages,limit=OPEN):
    require(type(limit) is int and limit>=0,'review budget')
    job=network.review(s,pages)
    g=network.g;z=s.z
    batch={x['key'].strip():x for x in sum(pages,[])}
    todo=list(job['held']);seen=set();prior={};new={};adverse=set()
    lines=defaultdict(set);bad=set(job['unseen_or_invalid'])
    refs=defaultdict(set)
    for i in z.new:
        for sid in explicit_notices(z.db[i]):refs[g.bank.alias.get(sid,sid)].add(i)
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        if k in g.table:
            r=g.table[k]
            prior[k]=[r[q] for q in ['state','scope','text','use','evidence']]+[g.rules.get(k,[])]
            todo.extend(p for group in g.rules.get(k,[]) for p in group)
            adverse.update(g._actions.get(k,()))
            for i,ns in r['pins'].items():lines[i].update(ns)
        if k in batch:
            r=batch[k];new[k]=r
            pins,errors=anchors(r['evidence'],z)
            if errors or not pins:bad.add(k)
            for i,ns in pins.items():lines[i].update(ns)
            todo.extend(p for group in r['requires'] for p in group)
        if k not in batch and k not in g.table:bad.add(k)
    for i in lines:
        canonical=g.bank.alias.get(i,i)
        adverse.update(g._notices.get(canonical,()))
        adverse.update(refs.get(canonical,()))
    view={i:sorted(ns) for i,ns in sorted(lines.items())}
    view.update(dict.fromkeys(sorted(adverse)))
    if any(i not in z.db for i in view):raise ValueError('missing prior source')
    for i in view:
        if i in s.sources:s.check(i)
    text=''
    if seen:
        text='\n'.join(['复核 '+z.epoch+' '+job['ticket'][:16],z.words,
           '待判事项 '+fmt(job['held']),'未充分读取 '+fmt(sorted(bad)),
           '同批提议 '+fmt(new),'旧登记 [状态,范围,文本,用途,依据,前提组] '+fmt(prior),
           '不利更正 '+fmt(sorted(adverse)),z.render(view)])
    n=tokens(text)
    return dict(text=text if n<=limit else '',needed=n,tokens=n if n<=limit else 0,over=n>limit,
                ticket=fp([job['ticket'],text]),view=view,prior=sorted(prior),current=sorted(new),
                held=job['held'],unresolved=sorted(bad),can_authorize=False)
