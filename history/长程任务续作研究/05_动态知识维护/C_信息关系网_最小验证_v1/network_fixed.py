"""Small append-only property graph. Payloads reference immutable version notes."""
from model import *
import sqlite3,collections
PRIO={'工作指示':1,'本期指令':2,'通用规范':3}
RANK={'交付件':0,'二手陈述':1,'阶段结论':2,'一手材料':3}
def ticks():return time.perf_counter_ns()
def ms(t):return round((ticks()-t)/1e6,4)
def edges(a,b,r,why=''):
    return {'a':a,'b':b,'rel':r,'why':why}
def words(s):
    out=[]
    for u in re.findall(r'[a-z0-9_]+|[\u3400-\u9fff]+',s.lower()):
        out+=([u] if u.isascii() or len(u)==1 else [u[j:j+2]for j in range(len(u)-1)])
    return out
def rank(nodes,goal):
    tokens=list(dict.fromkeys(words(goal)))
    if not tokens:return []
    c=sqlite3.connect(':memory:')
    try:
        c.execute('create virtual table items using fts5(id UNINDEXED,title,body)')
        c.executemany('insert into items values (?,?,?)',
            ((i,' '.join(words(n['topic']+' '+n['file'])),' '.join(words(n['text']))) for i,n in nodes.items()))
        return [i for i, in c.execute('select id from items where items match ? order by bm25(items,0,2,1),id',(' OR '.join('"'+s+'"' for s in tokens),))]
    finally:c.close()
def fresh_nodes(t):
    return [dict(id=t['id']+'.'+str(n),born=t['id'],file=v['file'],role=v['role'],text=v['text'],
           locator=f"materials/{t['id']}.json#/incoming/{n-1}",location=v['location'],sha256=sha(fmt(v)))
           for n,v in enumerate(t['incoming'],1)]
def scopeok(n,t):
    return n['scope'] in ['通用',t['scope']] and (n['role']!='本期指令' or n['born']==t['id'])
def before(nodes,links,t,fresh):
    series={x['file']:x for x in fresh}
    need(len(series)==len(fresh),'duplicate source version')
    prev={}
    for i,v in nodes.items():
        if v['role']!='交付件' and v['file'] in series:prev[v['file']]=i
    for file,i in prev.items():
        cur=series[file]
        need(cur['role']==nodes[i]['role'],'version type changed')
        links.append(edges(cur['id'],i,'换版','同名受管文件的新完整快照'))
    inactive={r['b'] for r in links if r['rel']=='换版'}
    spread(links,inactive,{'依赖','采用','输入'})
    known=[n for i,n in nodes.items() if i not in inactive and n['role']!='交付件']
    keys={n['id']for n in known}
    return known,[r for r in links if r['a'] in keys and r['b'] in keys]
def spread(links,s,types):
    while True:
        old=len(s)
        s.update(r['a'] for r in links if r['rel']in types and r['b']in s)
        if len(s)==old:return s
def update(nodes,links,t,fresh,known,d):
    now={n['id'] for n in fresh}
    labels={n['id']:n for n in d['items']}
    need(set(labels)==now and len(labels)==len(d['items']),'incorrect new ids: '+str(labels.keys()))
    valid=now|{n['id']for n in known}
    for x in fresh:
        k=x['id']
        need(k not in nodes,'recycled id')
        v=labels[k]
        need(len(v['topic'])>0 and v['scope']in ('通用','内部','对外'),v)
        nodes[k]=dict(x,topic=v['topic'],scope=t['scope'] if x['role']=='本期指令'else v['scope'])
    for e in d['links']:
        a,b=e['a'],e['b']
        need(a!=b and a in valid and b in valid and (a in now or b in now),e)
        need(e['rel'] in ('依赖','冲突','限定','关联')and e['why'],e)
        if e['rel']=='依赖':need(nodes[a]['role']=='阶段结论' and a in now,'unexpected dependency '+str(e))
        if e not in links:links.append(e)
    req,=[x['id'] for x in fresh if x['role']=='本期指令']
    need(set(d['needed'])<=valid,d['needed'])
    for i in sorted(set(d['needed'])-{req}):links.append(edges(req,i,'本次需要'))
    return req
def dag(nodes,links):
    parents={i:set() for i in nodes}
    for r in links:
        need(r['a'] in nodes and r['b'] in nodes,r)
        if r['rel'] in ('依赖','采用','输入'):parents[r['a']].add(r['b'])
    def visit(k,anc):
        need(k not in anc,('dependency cycle',k))
        for i in parents[k]:visit(i,anc|{k})
    for k in nodes:visit(k,set())
    return parents
def evaluate(nodes,links,t):
    parents=dag(nodes,links)
    inactive={r['b']:'已有新版 '+r['a'] for r in links if r['rel']=='换版'}
    for k,v in nodes.items():
        if not scopeok(v,t):inactive.setdefault(k,'非当前适用范围')
        if v['role']=='阶段结论' and not parents[k]:inactive.setdefault(k,'无前提')
    def close(reason):
        old=set(reason)
        for item in sorted(spread(links,old.copy(),{'依赖','采用','输入'})-old):reason[item]='前提或交付输入已不可用'
    close(inactive)
    conflicts=[]
    for e in links:
        a,b=e['a'],e['b']
        if e['rel']!='冲突' or a in inactive or b in inactive:continue
        r1,r2=nodes[a]['role'],nodes[b]['role']
        priority=PRIO if r1 in PRIO and r2 in PRIO else RANK if r1 in RANK and r2 in RANK else {}
        x,y=priority.get(r1,0),priority.get(r2,0)
        # A secondary account has no authority to suspend a policy.
        if r1=='二手陈述' and r2 in PRIO:x,y=0,1
        if r2=='二手陈述' and r1 in PRIO:x,y=1,0
        conflicts.append(dict(a=a,b=b,loser=a if x<y else b if x>y else '',why=e['why']))
    for z in conflicts:
        if z['loser']:inactive[z['loser']]='同范围冲突，低权限或低可信来源'
    blocked=set()
    for z in conflicts:
        if not z['loser'] and z['a'] not in inactive and z['b'] not in inactive:blocked.update([z['a'],z['b']])
    blocked=spread(links,blocked,{'依赖','采用','输入'})
    for k in blocked:inactive[k]='冲突未消解或依赖未决'
    for k,v in nodes.items():
        if v['role']=='二手陈述':inactive.setdefault(k,'二手陈述仅供定位，不作一手依据')
    close(inactive)
    states={k:inactive.get(k,'有效') for k in nodes}
    return states,conflicts,blocked,parents
def retrieve(nodes,links,t,req):
    state,conflict,blocked,parents=evaluate(nodes,links,t)
    live={k:n for k,n in nodes.items()if k not in {e['b'] for e in links if e['rel']=='换版'}
          and scopeok(n,t) and n['role']!='交付件'}
    ranked=rank(live,t['goal']+' '+nodes[req]['text'])
    intent={r['b']for r in links if r['a']==req and r['rel']=='本次需要'}
    rules={k for k,n in live.items()if n['role'] in PRIO}
    # Graph roots from full-text matching, explicit task relations, and mandatory policies.
    roots=set(ranked)|intent|rules
    chosen=set(roots)
    while True:
        old=len(chosen)
        for e in links:
            a,b=e['a'],e['b']
            if a not in live or b not in live:continue
            if a in chosen and e['rel'] in ('依赖','冲突','限定'):chosen.add(b)
            if b in chosen and e['rel'] in ('限定','冲突'):chosen.add(a)
        if len(chosen)==old:break
    holds=sorted(chosen&blocked)
    ordered=list(dict.fromkeys([req]+ranked+sorted(chosen)))
    keep=[k for k in ordered if k in live and k in chosen and state[k]=='有效']
    if not any(nodes[k]['role']=='一手材料' for k in keep):holds.append('缺少一手依据')
    if req not in keep:holds.append('本期要求与上位约束不相容')
    packet=dict(委托=t['goal'],适用范围=t['scope'],信息=[dict(id=k,类型=nodes[k]['role'],材料=nodes[k]['file'],正文=nodes[k]['text']) for k in keep],
        依赖=[(r['a'],r['b'])for r in links if r['rel']=='依赖'and r['a'] in keep and r['b'] in keep])
    out=dict(stage=t['id'],state=state,ranked=ranked,explicit=sorted(intent),reached=sorted(chosen),hold=holds,
             conflicts=conflict,selected=keep if not holds else [],packet=packet if not holds else None)
    return json.loads(fmt(out))
def commit_result(nodes,links,t,record,ret,home):
    id=t['id']+'.out'
    body=record['body']
    need(body.strip() and set(record['used'])<=set(ret['selected']) and len(record['used'])>0,record)
    nodes[id]=dict(id=id,born=t['id'],file='阶段交付稿',role='交付件',topic=t['goal'],scope=t['scope'],
          locator=str((home/'result.json').relative_to(ROOT)),location='Sol 正式答复',sha256=sha(fmt(record)),text=body)
    used=set(record['used'])
    for k in ret['selected']:links.append(edges(id,k,'采用'if k in used else '输入','自报采用'if k in used else '输入可见，未声明使用'))
    dag(nodes,links)
def graph_export(nodes,links,t):
    state,conflicts,blocked,_=evaluate(nodes,links,t)
    return dict(tag=t['id'],nodes=nodes,links=links,state=state,conflicts=conflicts)
