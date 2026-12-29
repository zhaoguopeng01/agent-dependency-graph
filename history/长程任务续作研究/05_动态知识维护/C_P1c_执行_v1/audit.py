"""Audit all calls, parent isolation, archival consistency and independently readable evidence."""
from runner import *
def audit(which):
    receipts=[];anon=[];seen=set();passed=0
    for c in subset(which):
        for i in range(4):
            tt=task(c,i)
            source=[doc for j in ([0,1,i] if i>1 else range(i+1))for doc in task(c,j)['docs']]
            lookup={d['id']:d for d in source}
            ref=c['gold'][i]
            for arm in METHODS+(DIAG if i>1 else []):
                d=RUN/c['id']/arm/str(i)
                r=g.read(d/'out.json')
                assert not r['exceeded'] and r['arm']==arm and r['task']==g.sha(g.fmt(tt))
                prior=g.read(d.parent/str(min(i-1,1))/'out.json')['state'] if i and arm in METHODS else None
                assert r['prev']==g.sha(g.fmt(prior))
                s=r['state'];p=s['packet'];answer=r['answer']
                assert p['goal']==tt['goal'] and p['scope']==tt['scope']
                ids=[z['id']for z in p['docs']]
                assert all(lookup[z['id']]==z for z in p['docs'])
                assert [k for k in lookup if k in ids]==ids
                if arm in METHODS:assert s['archive']==source
                else:
                    original=g.read(RUN/c['id']/arm[:-1]/str(i)/'out.json')['state']
                    assert r['attached']==g.sha(g.fmt(original)) and p==dict(original['packet'],note='')
                if arm=='R':assert p==m.packet(tt,source,'')
                bills=r['bills']
                assert len(list(d.glob('*/usage.json')))==len(bills) and bills[-1]['part']=='reader'
                assert len(list(d.glob('*/try*/answer.json')))==len(bills)
                for fee in bills:
                    part=fee['part'];path=d/part
                    assert fee['thread'] not in seen
                    seen.add(fee['thread'])
                    q=g.read(path/'request.json')
                    assert q['model']=='gpt-6.2-sol' and q['reasoning_effort']=='medium'
                    assert len(q['messages'])==1 and q['messages'][0]['role']=='user'
                    assert fee['window']==475000 and fee['request_sha256']==g.sha(g.fmt(q))
                    if part=='reader':
                        assert q==g.bridge.request('G',m.READER+'\n'+g.fmt(p),m.READER_SCHEMA)
                    raw,=list(path.glob('try*/answer.json'))
                    au=g.read(raw)['raw']['audit']
                    assert au['per_call_ephemeral'] and au['isolated_dynamic_tools']
                    assert not au['tools_requested'] and not au['inherited_sources']
                assert r['total']==sum(u['input']+u['output']for u in bills)
                tok=bills[-1]['input']+bills[-1]['output']
                code=g.sha('p1c-'+str(SEED)+c['id']+str(i)+arm)[:10]
                passed+=1
                anon.append(dict(code=code,case=c['id'],time=i,current=tt['goal'],source=source,
                                 handed=ids,note=p['note'],answer=answer,gold=ref))
                receipts.append(dict(code=code,case=c['id'],time=i,arm=arm,path=str((d/'out.json').relative_to(P)),
                        sha=sha(d/'out.json'),pred=answer['action'],expected=ref['action'],
                        refs=any(set(eq)<=set(ids) for eq in ref['evidence']),used_ok=set(answer['used'])<=set(ids),
                        citation=any(set(eq)<=set(answer['used']) for eq in ref['evidence']),
                        docs=len(ids),of=len(source),attached=ids,
                        reread=s.get('reread',[]),prefetch=s.get('prefetch',[]),requested=s.get('requested',[]),
                        fallback=s.get('fallback',''),unknown=s.get('unknown',[]),
                        packet_hash=g.sha(g.fmt(p)),bytes=len(g.fmt(p).encode()),total=r['total'],
                        maintenance=r['total']-tok,reader=tok,reader_input=bills[-1]['input'],calls=len(bills),
                        cached=sum(u['cached']for u in bills),wall=sum(u['wall']for u in bills)))
    assert len({v['code']for v in anon})==passed==20*len(subset(which))
    random.Random(SEED+ord(which)).shuffle(anon)
    g.put(P/f'audit_{which}.json',dict(lock=sha(P/'lock.json'),threads=len(seen),entries=receipts))
    g.put(P/f'blind_{which}.json',anon)
    print(which,'outputs',passed,'calls',len(seen))
    for arm in METHODS+DIAG:
        seq=[v for v in receipts if v['arm']==arm]
        terminal=[x for x in seq if x['time']>=2]
        print(arm,'final',len(terminal),'label',sum(x['pred']==x['expected']for x in terminal),'refs',sum(x['refs']for x in terminal),'total',sum(x['total']for x in seq),'flags',[(x['case'],x['time'])for x in seq if x['fallback']or x['unknown']or not x['used_ok']])
if __name__=='__main__':audit(sys.argv[1])
