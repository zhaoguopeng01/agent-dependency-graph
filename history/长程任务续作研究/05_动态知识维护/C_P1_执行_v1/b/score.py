"""Blind review export and predeclared mechanical checks. Never imported by experiment.py."""
import sys,random
from experiment import P,BASE,RUN,METHODS,g,sha
def evidence(pair,i,ref):
    allowed=ref['evidence'][:]
    if pair=='P5':allowed.append([['A'],['A','C'],['A']][i])
    return allowed
def build(batch,first=False):
    assert g.read(P/'lock.json')['settings']['files']['score.py']==sha(P/'score.py')
    gold=g.read(BASE/'gold.json')
    tasks=[v for v in g.read(BASE/'inputs.json') if v['batch']==batch]
    if first:tasks=tasks[:1]
    audit=[];blind=[];threads=set();seen=[]
    for c in tasks:
        pair=c['pair']
        for i,t in enumerate([c['base']]+c['branches']):
            visible=(c['base']['docs'] if i else [])+t['docs']
            source={d['id']:d for d in visible}
            for m in METHODS:
                d=RUN/pair/m/str(i); r=g.read(d/'out.json')
                assert r['task']==g.sha(g.fmt(t))
                assert r['old']==g.sha(g.fmt(g.read(d.parent/'0/out.json')['state'] if i else None))
                for u in r['usage']:
                    assert u['thread'] not in threads and u['window']==475000
                    threads.add(u['thread'])
                st=r['state'] or {};p=st.get('packet',{'docs':[],'note':''})
                assert all(source[x['id']]==x for x in p['docs'])
                ref=gold[pair][i];sol=r['decision'] or {}
                groups=evidence(pair,i,ref)
                ids=[z['id'] for z in p['docs']]
                enough=any(set(group)<=set(ids) for group in groups)
                ack=any(set(group)<=set(sol.get('used',[])) for group in groups)
                cite_ok=set(sol.get('used',[]))<=set(ids)
                if m=='G2':
                    act=[x['action'] for x in st.get('details',{}).get('out',{}).values()]
                    init=act[0] if act and len(set(act))==1 else ('PARTIAL' if act else '')
                else:init=''
                code=g.sha('p1blind-139|'+pair+str(i)+m)[:10]
                aug=dict(code=code,pair=pair,t=i,method=m,expected=ref['action'],action=sol.get('action','FAIL'),
                    action_ok=sol.get('action')==ref['action'],valid=r['status']=='ok',g2_pred=init,
                    in_packet=enough,reader_refs=ack,cite_ok=cite_ok,ids=ids,used=sol.get('used',[]),
                    reread=st.get('reread',[]),unknown=st.get('unknown',[]),tokens=r['total'],ncall=len(r['usage']),
                    chars=len(g.fmt(p)),sha=sha(d/'out.json'))
                audit.append(aug)
                blind.append(dict(code=code,pair=pair,t=i,current=t['goal'],source=visible,ref=ref,
                                  allowed=groups,handed=ids,note=p['note'],answer=sol))
    random.Random(845+batch).shuffle(blind)
    return dict(records=audit,threads=len(threads),lock=sha(P/'lock.json')),blind
if __name__=='__main__':
    batch=int(sys.argv[1]);first='first' in sys.argv
    a,b=build(batch,first)
    label='smoke' if first else str(batch)
    g.put(P/('audit'+label+'.json'),a);g.put(P/('blind'+label+'.json'),b)
    for m in METHODS:
        rows=[r for r in a['records'] if r['method']==m and r['t']]
        print(m,len(rows),{k:sum(r[k] for r in rows) for k in ['valid','in_packet','action_ok','reader_refs','tokens']},'g2',[(r['pair'],r['t']) for r in rows if r['g2_pred'] and r['g2_pred']!=r['expected']])
    print('threads',a['threads'])
