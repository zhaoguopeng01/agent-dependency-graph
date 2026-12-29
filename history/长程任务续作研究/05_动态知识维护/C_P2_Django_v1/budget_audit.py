"""Offline integrity, packet and cost accounting. Only first responses count."""
from trial import *
from residual import residue
def stats(i):
    return P/'audit'/f'T{i}.json'
def audit(i,live):
    rows=[]; seen=set(); anonymous=[]
    idx={}
    for k in range(1,i+1):
        b=g.read(P/'inputs'/f'T{k}.json')
        for d in b['raw']+b['docs']:
            assert d['id']not in idx
            idx[d['id']]=d
        for d in b['docs']:
            source=idx[b['meta'][d['id']]['src']]['text'].splitlines(keepends=True)
            blocks=list(re.finditer(r'^L([0-9]+)-([0-9]+)\n',d['text'],re.M))
            assert blocks and blocks[0].start()==0
            for j,z in enumerate(blocks):
                orig=''.join(source[int(z[1])-1:int(z[2])])
                sent=d['text'][z.end():blocks[j+1].start() if j+1<len(blocks)else None]
                assert sent.rstrip('\n')==orig.rstrip('\n'),d['id']
    for arm in ORDER:
        home=RUN/f'T{i}'/arm
        r=g.read(home/'result.json');s=r['state'];q=r['answer']
        assert r['method']==arm and r['stage']==i and r['box']==sha(P/'inputs'/f'T{i}.json')
        assert r['lock']==sha(P/'lock.json')
        assert g.read(home/'begin.json')['utc']>=g.read(P/'lock.json')['utc']
        if i==2:
            assert r['parent']==sha(RUN/'T1'/arm/'result.json')
            assert g.read(home/'begin.json')['utc']>=g.read(P/'approved_1.json')['utc']
        absent=s is None
        if absent:
            assert i==2 and arm=='B4'
            s,res=residue(arm)
        assert s is not None,(arm,r['issue'])
        assert {x['id']:x for x in s['archive']}==idx
        bills=r['bills']
        assert len(list(home.glob('*/usage.json')))==len(bills)==len(list(home.glob('*/try*/answer.json')))
        assert not list(home.glob('*/try*/unresolved.json'))
        for fee in bills:
            f=home/fee['part']
            req=g.read(f/'request.json')
            assert req['model']==ident()['name'] and req['reasoning_effort']==ident()['effort']
            assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
            assert fee['request_sha256']==g.sha(g.fmt(req))
            assert fee['thread']not in seen and fee['window']==475000
            seen.add(fee['thread'])
            raw,=f.glob('try*/answer.json')
            au=g.read(raw)['raw']['audit']
            assert au['per_call_ephemeral'] and au['isolated_dynamic_tools']
            assert not au['tools_requested']and not au['inherited_sources']
            if fee['part']=='reader':assert req==g.bridge.request('G',WRITER+'\n'+g.fmt(s['packet']),WRITE)
        p=s['packet']
        assert (p['goal'],p['scope'])==(b['goal'],b['scope'])
        docs=p['docs']
        assert all(idx[x['id']]==x for x in docs)
        ids=[x['id']for x in docs]
        assert len(set(ids))==len(ids)
        assert (res['size'] if absent else r['packet_tokens'])==count(dict(note=p['note'],docs=docs))
        assert (q is not None)==(bills[-1]['part']=='reader')
        assert not q or (r['packet_tokens']<=16384 and not s['hold'])
        assert r['total']==cap(bills)
        if arm=='B4':
            for change in s['changes']:
                folder=home/f"encode{s['changes'].index(change):02}"
                z=g.read(folder/'request.json')['messages'][0]['content']
                ids_turn=change['ids']
                group=[idx[j]for j in ids_turn]
                doc='\n'.join(g.fmt([x['id'],x['file'],b['meta'][x['id']]['date'],x['role']])+'\n'+x['text']for x in group)
                assert '\n'.join('user: '+piece for piece in chunks(doc))in z
            assert s['store']['units']
            for part in ['maintain']+(['reread']if s['requested']else []):
                z=g.read(home/part/'request.json')['messages'][0]['content']
                assert sm.memory.RECOMPUTE_GUIDANCE in z and s['store']['render']in z
        if arm=='G0' and not s['hold']:
            assert [k for k in s['details']['final']['selected'] if k!=f'command{i}']==ids
        if arm=='G3' and i==2:
            earlier=g.read(RUN/'T1/G3/result.json')['state']
            last=set().union(*(reference(it)for it in earlier['events'][-1]['items']))
            assert not s['events'][-1]['replaced'] and set(s['prefetch'])==last
        code=g.sha('p2anon'+r['lock']+arm+str(i))[:9]
        main=sum(y['input']+y['output']for y in bills if y['part']=='reader')
        used=q['used']if q else []
        refs={k for ref in (q or {}).get('sources',[])for k in ref['refs']}
        timing=g.read(home/'time.json')
        row=dict(code=code,arm=arm,stage=i,issue=r['issue'],path=str((home/'result.json').relative_to(P)),
          sha=sha(home/'result.json'),total=r['total'],reader=main,maint=r['total']-main,count=len(bills),
          input=sum(y['input']for y in bills),output=sum(y['output']for y in bills),reason=sum(y['reason']for y in bills),
          cached=sum(y['cached']for y in bills),retries=sum(y['retries']for y in bills),
          request_max=max(y['input']for y in bills),reader_input=bills[-1]['input']if q else 0,wait=sum(y['wall']for y in bills),
          disk=sum(p.stat().st_size for p in home.rglob('*')if p.is_file()),elapsed=timing['elapsed'],peak=timing['process_peak_bytes'],
          ids=ids,used=used,unknown=s.get('unknown',[]),badrefs=sorted((refs|set(used))-set(ids)),
          sources=len((q or {}).get('sources',[])),read=s.get('reread',[]),asked=s.get('requested',[]),prefetch=s.get('prefetch',[]),
          packet=r['packet_tokens'],body=r['body_tokens'],fallback=s.get('fallback',''))
        if absent:
            row.update(ids=[],residual='residual_B4.json')
            p=None
        rows.append(row)
        anonymous.append(dict(code=code,packet=p,answer=q,issue=r['issue']))
        print(arm,r['issue']or '+',len(ids),r['packet_tokens'],r['body_tokens'],len(bills),row['total'],row['badrefs'])
    random.Random(20261219+i).shuffle(anonymous)
    stable(stats(i),dict(threads=len(seen),rows=rows),live)
    stable(P/'blind'/f'T{i}.json',anonymous,live)
    return rows
if __name__=='__main__':
    i=int(sys.argv[1]);stage(i,False);audit(i,'--build'in sys.argv)
