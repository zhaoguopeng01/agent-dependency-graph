"""Post-hoc structural links. No evaluator or external call, no extension of the archive."""
from act5 import *
REAL=(9,13,'wrong2','wrong3')
def relation(body,seg):
    # Produce dependencies between positions, do not import the truth of any sentence.
    heading=None;prev=None;edges=[];block=False;start=0
    for i,row in enumerate(seg):
        a=row['start'];b=row['end'];f=body[a:b]
        assert f==row['fragment']
        gap=body[start:a];start=b
        if has(r'^\s*(?:```|~~~)',f):block=not block;prev=None;continue
        if block or has(r'^\s*>',f):prev=None;continue
        if has(r'^\s*#{1,6}\s',f) or has(r'^\s*(?:状态|结论|摘要|决策|执行判断)\s*[:：]',f):
            heading=i if has('待|候|暂停|暂缓|阻断|允许|禁止|可直接|不[得能予可发]|已通过|通过后|须|确认|pending|hold|blocked|approved',f) else None
            prev=None;continue
        if has(r'\n[ \t]*\n|(?m:^[\t ]*(?:[-*+]|\d+[.)])\s)',gap+f[:10]):prev=None
        if heading is not None:edges.append((i,heading,'状态与本节'))
        if prev is not None and has(r'这些|上述|以上|前者|后者|该项|该条件|此时|据此|前述|两者|同理|因此|若[是有无]|若失败|否则|由此|相应地|以此|\b(?:these|those|therefore|otherwise|both)\b',f):
            edges.append((prev,i,'前提与承接'))
        prev=i
    return edges
def project(k):
    prev,n=sources(k);v=prev['input'];seg=prev['conditions'];cs=decode(prev)
    base,z=compute(v,cs,net=n,space='delivery',audit=True)
    initial={i for i,r in enumerate(base['rows']) if r['review']}
    edges=relation(v['上一份工作稿'],seg)
    # Both a structural condition and a primary review are required.
    facts={f'seed{i}':('on' if i in initial else 'off',[s['key']]) for i,s in enumerate(seg)}
    formula={}
    for p,c,kind in edges:
        x='ptr'+str(p)+':'+str(c)
        facts[x]=('on',[seg[p]['key'],seg[c]['key'],kind])
        formula.setdefault('extend'+str(c),[]).append(['seed'+str(p),x])
    local=Branches(n,'structural',facts,formula)
    y=initial|{int(x[6:]) for x in formula if needs(local.value(x))}
    # Independent no-graph implementation over the identical adjacency rule.
    assert y==initial|{c for p,c,_ in edges if p in initial}
    assert all(n.get(('structural',x)) is None for x in formula)
    assert n.links_at(len(n.trace))==dict(n.links)
    more={j for i in initial for j in (i-1,i,i+1) if 0<=j<len(seg)}
    def keys(ix):return [seg[i]['key'] for i in sorted(ix)]
    pkt=deepcopy(prev['packet']);pkt.pop('仅供反查，不代表结论改变或来源已证实',None)
    pkt['分开核对']=roles4.CHECK
    pos=roles4.excerpts(v)
    if pos:pkt['本期结果原文位置']=pos
    pack=submit(v,pkt,seg,keys(y))
    if k in REAL:
        actual=read(path(k))
        assert keys(initial)==sorted(actual['arms']['G']['selected'],key=lambda a:int(a.split('@')[1]))
    return dict(n=len(seg),core=keys(initial),r1=keys(y),neighbors=keys(more),
                r1_added=keys(y-initial),edges=[[seg[a]['key'],seg[b]['key'],t] for a,b,t in edges],
                removed=pack['removed'],budget=count(pack['packet']),package=pack['package'],
                log=sha(fmt(n.trace[-1])),extra_bytes=len(fmt(n.trace[-1]).encode()))
def build():
    return dict(code=digest(HERE/'context5.py'),plan=digest(HERE/'r1.md'),base=digest(PIN),
                cases={str(k):project(k) for k in K+('wrong2','wrong3')})
if __name__=='__main__':
    q=build();put(HERE/'r1.lock.json',q)
    for k,d in q['cases'].items():print(k,d['n'],len(d['core']),len(d['r1']),d['r1_added'],d['budget'],d['removed'])
