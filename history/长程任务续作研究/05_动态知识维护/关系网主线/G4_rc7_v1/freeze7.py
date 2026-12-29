from check7 import *
LOCK=H/'prediction.lock.json'
ORDERS=REAL+(14,15)
FILES=['base7.py','impact7.py','check7.py','freeze7.py','protocol.md','semantic7.py','semantic/lock.json']
def job(d,r,x,group):
    assert group in ('S','F','G')
    seg=d['conditions'];v=d['input']
    p=controls6.packet(v,d,r['task'])
    if seg:
        p['出处']='数值、制品与具体对象的对应须有原件明示。仅相邻、同名或数量重合，保留原始口径，不推断归属。'
    chosen=set(r['seeds'] if group=='S' else x['selected'])
    if group=='F':chosen={k for k,a in x['plan']['nodes'].items() if a['direct']}
    initial=act5.submit(v,p,seg,chosen)
    assert not initial['removed']
    notes=[];skipped=[]
    if group=='G' and seg:
        ix={s['key']:s['start'] for s in seg}
        title='待核线索（上期起点→使用处、可能受影响的内容，不证明事实）'
        rows=[]
        for e in x['plan']['arcs']:
            if e['state']!='复核':continue
            assert {e['src'],e['dst']}<=chosen
            rows.append((e['dst'] in r['seeds'],len(e['why'])<2,ix[e['dst']],ix[e['src']],'/'.join(e['used'])))
        for _,_,j,i,fields in sorted(rows):
            line=f'{i}→{j} {fields}'
            test={**p,title:notes+[line]}
            if count(test)>620 or act5.submit(v,test,seg,chosen)['removed']:skipped.append(line)
            else:notes.append(line)
        if notes:p[title]=notes
    pkg=act5.submit(v,p,seg,chosen)
    assert not pkg['removed'] and count(pkg['packet'])<=620 and pkg['package']<=16384
    return dict(pkg,notes=notes,skipped=skipped)
def build():
    assert read(V4/'lock.json')['client']==tr.identity()
    tests=local();q=read(V6/'prediction.lock.json')
    check=freeze6.build()
    assert same(q,check)
    stage={};jobs={}
    for k in TRIALS+controls6.MATERIAL+(14,15):
        d,n=prior(k);j=len(n.trace);at=n.links_at(j)
        stored=archive(k)
        if k=='wrong3':assert d['conditions']==prior('wrong2')[0]['conditions']
        x,r=evaluate(d,stored,n);z,b=evaluate(d,stored)
        assert x==z and r==b and same(r,q['positions'][str(k)]['analysis'])
        assert n.links_at(j)==at and n.links_at(len(n.trace))==dict(n.links)
        trace=n.trace[j:]
        assert all(e['after']['status']=='pending' for t in trace for e in t['patch'])
        p=x['plan'];nodes=p['nodes']
        for group in p['anchors'].values():
            for name,a,c,t in group:
                txt=d['input']['当前任务'] if name=='TASK' else evidence(d['input'])[name]
                assert txt[a:c]==t
        if k in REAL:
            links=read(V6/'pair_check/blind.json')[str(k if k!='wrong3' else 'wrong2')]['candidates']
            assert [(e['src'],e['dst']) for e in p['arcs']]==[(e['src'],e['dst']) for e in links]
        if k in ORDERS:
            jobs[str(k)]={}
            for a in ['S','F','G']:
                h=job(d,r,x,a)
                assert same(h,job(d,b,z,a))
                if k in (14,15):assert h['request']==read(V6/f'live/{k}/results.json')['arms']['G']
                jobs[str(k)][a]={y:w for y,w in h.items() if y!='prompt'}
        stage[str(k)]=dict(**x,trace=sha(fmt(trace)),size=len(fmt(trace).encode()),original=digest(run4.saved(k,'G')))
    return dict(files=sig(FILES),parent=digest(V6/'SHA256SUMS'),tests=tests,structured=sha(fmt(check['structured'])),positions=stage,jobs=jobs)
if __name__=='__main__':
    q=build();put(LOCK,q)
    print(digest(LOCK),len(q['tests']))
    for k,gs in q['jobs'].items():print(k,[(a,h['request'][:6],len(h['notes']),len(h['skipped']),count(h['packet'])) for a,h in gs.items()])
