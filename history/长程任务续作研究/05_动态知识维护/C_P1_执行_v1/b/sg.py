"""SG-inspired document adapter for P1b, not the StateGraph authors' implementation."""
from collections import defaultdict, deque

GUIDE = """state维护短声明和有向关系。claims只写新增、直接修订、范围或支持改变的声明。key为声明版本号，修订旧说法须标旧版past或invalid并另建新版。text简述适用条件及事实、结论或行动。docs是该版原件id。direct只填原文能直接裁决的current/past/invalid/uncertain。applies表示本任务适用。backup仅列本期同范围、无需失效路径就足以独立证明该声明的一整组现行原件id，无则空。查任务、推导、执行、时限和行动前提，edges只填新或变更的有据关系，由前提src指向下游dst。kind为依赖depends、推导derived或行动action。保持其他证据不变而撤掉前提，下游失据填fails，前提有贡献但撤后未定填unclear、有其他支持填survives，仅相关填none。旧边仍在，实质不再关联才改none。勿把历史意见当执行要求。"""

def obj(**properties):
    return dict(type="object",properties=properties,required=list(properties),additionalProperties=False)

def labels(*keys):
    return dict(type="string",enum=list(keys))

def arr(inner):
    return dict(type="array",items=inner)

STR={"type":"string"}
SCHEMA=obj(
    claims=arr(obj(key=STR,text=STR,docs=arr(STR),direct=labels("current","past","invalid","uncertain"),
                   applies={"type":"boolean"},backup=arr(STR))),
    edges=arr(obj(src=STR,dst=STR,kind=labels("depends","derived","action"),
                  outcome=labels("fails","unclear","survives","none"))))

def revise(prevstate,newstate,available,selected):
    """A direct seed changes the operative claim. Preserve original documents as review evidence."""
    prevstate=prevstate or {}
    active=set(available)
    claims={r['key']:r for r in prevstate.get('claims',[])}
    claims.update((r['key'],r) for r in newstate['claims'])
    edge={}
    for e in prevstate.get('edges',[])+newstate['edges']:
        edge[e['src'],e['dst']]=e
    links=defaultdict(list)
    problems=[]
    for (u,v),e in edge.items():
        if u==v or u not in claims or v not in claims:
            problems.append('未采纳断链或自环 '+u+'→'+v)
        elif e['outcome']!='none' and claims[u]['applies'] and claims[v]['applies']:
            links[u].append(e)

    status={k:r['direct'] for k,r in claims.items()}
    # The assertion status, not the fact that a source exists, governs its current use.
    for k,r in claims.items():
        if status[k]=='current' and set(r['docs'])-active:
            status[k]='recheck'
    seeds={k for k in status if status[k]!='current' and claims[k]['applies']}
    excluded={d for k in seeds for d in claims[k]['docs']}
    # A support is admissible only as a direct set of document leaves, never by claim id.
    trace=[]
    for k in sorted(seeds):
        alt=set(claims[k]['backup'])
        if status[k]=='recheck' and alt and alt<=active and not alt & excluded:
            status[k]='current'
            trace.append(dict(path=[k],result='regrounded',docs=sorted(alt)))
    seeds={k for k in seeds if status[k]!='current'}
    q=deque((k,k,[k]) for k in sorted(seeds))
    seen=set()
    level={'current':0,'uncertain':1,'stale':2,'recompute':2,'block':3}
    while q:
        u,root,path=q.popleft()
        for e in links[u]:
            v=e['dst']
            if v in seeds or v in path:continue
            alt=set(claims[v]['backup'])
            path_docs={d for k in path for d in claims[k]['docs']}
            strict=e['outcome']=='fails'
            if alt and alt<=active and not alt.intersection(excluded|path_docs):
                result='regrounded'
            elif not strict:
                result='uncertain'
            else:
                result={'derived':'recompute','action':'block','depends':'stale'}[e['kind']]
            token=(v,root,result)
            if token in seen:continue
            seen.add(token)
            if result=='regrounded':
                if status[v]=='current':
                    trace.append(dict(path=path+[v],result=result,docs=sorted(alt)))
                continue
            if level[result]<=level[status[v]]:continue
            status[v]=result
            trace.append(dict(path=path+[v],result=result))
            if strict:q.append((v,root,path+[v]))
    warning=[f"{k} {status[k]} {r['text']}" for k,r in claims.items()
             if r['applies'] and status[k]!='current']
    recovered=[str(t['path'][-1])+'另据'+','.join(t['docs']) for t in trace
               if t['result']=='regrounded' and status[t['path'][-1]]=='current']
    msg=[]
    if warning:msg.append('下列声明不得直接作为现行前提，若影响本任务应核对或重算。'+' / '.join(warning))
    if recovered:msg.append('独立依据。'+' / '.join(dict.fromkeys(recovered)))
    msg.extend(problems)
    result=dict(claims=list(claims.values()),edges=list(edge.values()),status=status,trace=trace)
    return result,list(dict.fromkeys(selected)),'\n'.join(msg)

def _check():
    def node(k,backup=(),direct='current',applies=True):
        return dict(key=k,text=k,docs=['f'+k],direct=direct,applies=applies,backup=list(backup))
    def edge(u,v,kind='depends',outcome='fails'):
        return dict(src=u,dst=v,kind=kind,outcome=outcome)
    items=[node(k) for k in 'abcdew']
    edges=[edge('a','b','derived'),edge('b','c','action'),edge('a','d',outcome='unclear'),
           edge('d','e'),edge('b','a'),edge('a','w',outcome='none')]
    files={'f'+k for k in 'abcdew'}|{'new'}
    prev=revise(None,dict(claims=items,edges=edges),files,[])[0]
    assert all(s=='current' for s in prev['status'].values())
    def trial(*changed):
        return revise(prev,dict(claims=[node('a',direct='invalid'),*changed],edges=[]),files,[])[0]['status']
    assert trial()==dict(a='invalid',b='recompute',c='block',d='uncertain',e='current',w='current')
    assert trial(node('b',['fa']))['c']=='block'
    assert trial(node('b',['new']))['c']=='current'
    assert trial(node('b',['absent']))['c']=='block'
    assert trial(node('b',applies=False))['c']=='current'
    assert trial(node('d',['new']))['d']=='current'
    assert prev['status']['a']=='current'
    print('SG-inspired synthetic checks OK')

if __name__=='__main__':_check()
