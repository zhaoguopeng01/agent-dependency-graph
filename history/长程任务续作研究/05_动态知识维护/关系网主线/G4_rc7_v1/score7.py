from freeze7 import *
from score6 import mark
import semantic7
ARMS=['S','G6','all','F','rule','G']
def allpos(q,labels):
    results=[]
    for row in labels:
        k=row['k'];p=q['positions'][str(k)];z=p['plan'];key=row['key'];v=z['nodes'][key]
        a=z['arcs'];before=read(V6/'prediction.lock.json')['positions'][str(k)]['analysis']
        inlinks=[e for e in a if e['dst']==key and z['nodes'][e['src']]['seed']]
        reached=[e for e in inlinks if e['state']=='复核']
        results.append(dict(k=k,key=key,label=row['label'],why=row['why'],S=v['seed'],G6=key in before['selected'],
            all=bool(inlinks) or v['seed'],F=v['direct'],rule=v['direct'] or any('rule' in e['why'] for e in reached),
            G=key in p['selected'],backup=bool(reached),stop=v['stop']))
    return results
def positions(q):
    prior=read(V6/'scores.json')['items']
    items={x:allpos(q,l) for x,l in [('archive',prior['position']),('remaining',prior['hidden']),('second',read(H/'sensitivity/labels.json'))]}
    items['primary']=items['archive']+items['remaining']
    assert len(items['primary'])==len(items['second'])==134
    def keys(l):return {(str(x['k']),x['key']) for x in l}
    assert keys(items['primary'])==keys(items['second'])
    marks={k:mark(s,ARMS+['backup']) for k,s in items.items()}
    for x in ('legacy','tail'):marks[x]=mark(prior[x],['G6'])
    return marks,items
def cp(rows,method):
    yes=lambda a:a['label']=='影响'
    return dict(n=len(rows),impact=sum(map(yes,rows)),alerts=sum(r[method] for r in rows),
                hit=sum(r[method] and yes(r) for r in rows),miss=sum(not r[method] and yes(r) for r in rows),
                extra=sum(r[method] and not yes(r) for r in rows),
                nonexistent=sum(r[method] and r['label']=='关系不成立' for r in rows))
def direction(q):
    comparisons={};rows=[];totals=Counter()
    for k in REAL:
        key=str(k if k!='wrong3' else 'wrong2')
        p=q['positions'][str(k)]['plan'];ref=read(V6/'pair_check/blind.json')[key]['candidates']
        ls=semantic7.one(k)
        for e,idx in zip(p['arcs'],ref):
            a,b=e['src'],e['dst']
            assert a==idx['src'] and b==idx['dst']
            z=next(x for x in read(H/'edge_review/labels.json') if str(x['k'])==str(k) and x['id']==idx['id'])
            src=p['nodes'][a]['seed'];dst=p['nodes'][b]['seed']
            m=ls['labels'].get(z['id'],'?')
            rows.append(dict(**z,src=a,dst=b,all=True,source=src,both=src and dst,G=e['state']=='复核',
              trace=e['state'] in ('复核','追溯'),M=m=='Y',MU=m in 'YU',semantic=m,rule=e['state']=='复核' and 'rule' in e['why'],read=e['used']))
        if k!='wrong3':
            explicit={(x['src'],x['dst']) for x in read(V6/'edge_ref/edges.json') if str(x['k'])==key and x['certain']}
            pairs={(e['src'],e['dst']) for e in p['arcs']}
            totals.update(dict(unique=len(pairs),ref=len(explicit),matched=len(explicit&pairs)))
    assert len(rows)==len({(x['k'],x['id']) for x in rows})==127
    for k in REAL+('total',):
        sample=[r for r in rows if k=='total' or r['k']==k]
        comparisons[str(k)]={a:cp(sample,a) for a in ('all','source','both','G','trace','M','MU','rule')}
    return dict(marks=comparisons,candidates=dict(totals),items=rows)
def score(q):
    for tag in ('edge_review','sensitivity'):
        subprocess.run([sys.executable,'-B','verify.py'],cwd=H/tag,stdout=subprocess.DEVNULL,check=True)
    marks,items=positions(q);dx=direction(q)
    tests={g:not marks[g][a]['miss'] and not marks[g][a]['missing_unknown'] for g,a in
       [('legacy','G6'),('tail','G6'),('primary','G')]}
    tests.update(tail_limit=marks['tail']['G6']['extra']<=11,limit=marks['primary']['G']['extra']<47,
        groups=all(marks[x]['G']['extra']<=marks[x]['S']['extra'] for x in ['archive','remaining']),
        candidates=dx['candidates']['matched']>=57,unit=len(q['tests'])>=48,
        new_risk=not [r for r in items['second'] if r['label'] in ['应复查','不确定'] and not r['G'] and (r['G6'] or r['S'])])
    return dict(tests=tests,position=marks,details=items,direction=dx)
if __name__=='__main__':
    q=build();assert same(q,read(LOCK))
    z=score(q);put(H/'scores.json',z)
    print(z['tests'],z['direction']['marks']['total'])
    for k in ('primary','second'):print(k,z['position'][k])
