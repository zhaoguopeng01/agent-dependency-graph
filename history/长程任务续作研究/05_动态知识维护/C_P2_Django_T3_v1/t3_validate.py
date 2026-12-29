"""Independent audit of artifacts. Do not call the supplier here."""
from t3_run import *
import re,ast
def syntax(body):
    out=[]
    for block in re.finditer(r'^\x60{3}(?:python|py)\b[^\n]*\n(.*?)^\x60{3}',body,re.M|re.I|re.S):
        x=dict(line=body[:block.start(1)].count('\n')+1,ok=True)
        try:ast.parse(block[1])
        except SyntaxError as e:x.update(ok=False,detail=str(e),at=x['line']+e.lineno-1)
        out.append(x)
    return out
def audit(i,save=False):
    assert i==3
    stage3(False)
    records=[];anonymous=[]
    files={}
    for j in range(1,i+1):
        origin=ROOT if j==3 else V1
        b=g.read(origin/f'inputs/T{j}.json')
        for d in b['raw']+b['docs']:
            uid=d['id']
            assert uid not in files and uid.startswith(str(j))
            meta=b['meta'][uid]
            raw=origin/f'sources/T{j}'/meta['loc']
            if uid[1]=='F':assert d['text']==raw.read_text()
            else:
                lines=raw.read_text().splitlines(keepends=True)
                starts=list(re.finditer(r'^L(\d+)-(\d+)\n',d['text'],re.M))
                assert starts and starts[0].start()==0
                for q,x in enumerate(starts):
                    orig=''.join(lines[int(x[1])-1:int(x[2])]).rstrip('\n')
                    end=starts[q+1].start()if q+1<len(starts)else None
                    assert orig==d['text'][x.end():end].rstrip('\n')
            files[uid]=d
    seen=set()
    for a in ARMS:
        f=RUN/f'T{i}'/a
        r=g.read(f/'result.json')
        s=r['state'];ans=r['answer'];fees=r['bills'];issue=r['issue']
        prev=g.read(V2/f'runs/T2/{a}/result.json')['state']if i==3 else None
        assert r['prev_hash']==h(prev) and r['parent']==(sha(V2/f'runs/T2/{a}/result.json') if i==3 else None)
        earliest=g.read(LOCK)['utc']
        assert g.read(f/'begin.json')['utc']>=earliest
        assert not list(f.rglob('unresolved.json'))
        assert len(fees)==len(list(f.glob('*/usage.json')))==len(list(f.glob('*/try*/answer.json')))
        assert cap(fees)==r['total']
        steps=[x['part']for x in fees]
        assert steps.count('reselect')<=1 and steps.count('reader')<=1 and steps.count('reread')<=1
        for fee in fees:
            part=fee['part'];z=f/part
            req=g.read(z/'request.json')
            assert fee['thread']not in seen and fee['window']==475000 and h(req)==fee['request_sha256']
            seen.add(fee['thread'])
            assert req['model']==ident()['name'] and req['reasoning_effort']==ident()['effort']
            assert len(req['messages'])==1 and req['messages'][0]['role']=='user'
            one,=z.glob('try*/answer.json')
            au=g.read(one)['raw']['audit']
            assert au['per_call_ephemeral'] and au['isolated_dynamic_tools'] and not au['tools_requested'] and not au['inherited_sources']
            p=req['messages'][0]['content']
            if part in ('maintain','reread'):assert '单件成本 '+g.fmt(meter(list(files.values()))) in p
            if part=='reader':assert req==g.bridge.request('G',v.WRITER+'\n'+g.fmt(s['packet']),v.WRITE)
        issued=ans is not None
        assert ('reader'in steps)==issued
        assert r['total']<=BUD or issue=='budget'
        assert issue or (issued and r['body_tokens']<=OUT and ans['body'].strip())
        ids=[];first=[];read=[];prefetch=[];more=[];pkt=None;asked=[];bad=[]
        if s is not None:
            assert {d['id']:d for d in s['archive']}==files
            pkt=s['packet'];initial=r['initial_packet']
            assert measure(pkt)==r['final'] and measure(initial)==r['feedback']['initial']
            assert r['feedback']['reselect']==(cost(initial)>PACK)
            assert len([x for x in r['requests'] if x['step']=='reselect'])==int(cost(initial)>PACK)
            for y in (pkt,initial):
                assert y['goal']==b['goal']and y['scope']==b['scope']
                assert all(d==files[d['id']]for d in y['docs'])
                assert len(y['docs'])==len(set(x['id']for x in y['docs']))
            if cost(initial)<=PACK:assert pkt==initial and not r['reselection']
            if issued:assert cost(pkt)<=PACK
            read=s['reread'];asked=s.get('requested',[]);prefetch=s.get('prefetch',[])
            ids=r['final']['ids'];first=r['feedback']['initial']['ids']
            bad=s.get('unknown',[])
            if a=='G2':assert len(s['details']['events'])==i
            if a=='G3':
                assert len(s['events'])==i
                oldrefs=set().union(*(v.reference(x) for x in prev['events'][-1]['items']))if prev else set()
                more=sorted(set(prefetch)-oldrefs)
                assert set(prefetch)<=set(read)
            if a=='B4':
                assert all('encode%02d'%k in steps for k in range(len(s['changes'])))
                assert s['store']['turn']==len(s['turnmap'])
                for part in ['maintain']+(['reread']if 'reread'in steps else []):
                    assert s['store']['render']in g.read(f/part/'request.json')['messages'][0]['content']
        elif (f/'maintain/usage.json').exists():
            asked=json.loads(v.readout(f/'maintain')).get('read',[])
            if 'reread'in steps:read=sorted(set(asked)&set(files))
        old=lambda seq:sorted({k for k in seq if k[:1] in ('1','2')})
        used=(ans or {}).get('used',[])
        src=(ans or {}).get('sources',[])
        cite={k for x in src for k in x['refs']}
        code=g.sha('T3-django-v3-'+sha(f/'result.json'))[:10]
        fields={x['part']:x['input']+x['output'] for x in fees}
        records.append(dict(code=code,arm=a,issue=issue,issued=issued,initial=cost(r['initial_packet'])if s else None,
           final=cost(pkt)if pkt else None,body=r['body_tokens'],selected=ids,before=first,removed=sorted(set(first)-set(ids)),
           added=sorted(set(ids)-set(first)),used=used,read=read,requested=asked,prefetch=prefetch,additional=more,
           unknown=bad,unknown_request=sorted(set(asked)-set(files)),fallback=(s or {}).get('fallback',''),
           old_read=old(read),old_selected=old(ids),old_added_without_read=sorted(set(old(ids))-set(read)),old_T1_not_T2_packet=sorted(k for k in ids if k[0]=='1'and k not in {x['id']for x in prev['packet']['docs']}),old_sent=old(ids)if issued else [],old_used=old(used),old_cited=old(cite),
           bad_refs=sorted((cite|set(used))-set(ids)),sources=len(src),syntax=syntax((ans or {}).get('body','')),
           fees=fields,initial_cost=cap(fees)-fields.get('reader',0)-fields.get('reselect',0),maint=cap(fees)-fields.get('reader',0),
           reselect=fields.get('reselect',0),reader=fields.get('reader',0),total=cap(fees),calls=len(fees),
           state_bytes=len(g.fmt({k:v for k,v in s.items()if k not in ['archive','packet']}).encode())if s else None,
           peak=max((x['input']for x in fees),default=0),wall=round(sum(x['wall']for x in fees),3),
           **{k:sum(x[k]for x in fees)for k in ['input','output','reason','cached','retries']}))
        anonymous.append(dict(code=code,packet=pkt,answer=ans))
        print(i,a,issue or '+',records[-1]['initial'],records[-1]['final'],r['body_tokens'],r['total'],bad,records[-1]['bad_refs'])
    historic_threads={g.read(q)['thread']for q in (V2/'runs').rglob('usage.json')}
    assert not (seen & historic_threads)
    random.Random(371+i).shuffle(anonymous)
    stable(ROOT/f'audit_{i}.json',records,save)
    stable(ROOT/f'blind/T{i}.json',anonymous,save)
    return records
if __name__=='__main__':audit(int(sys.argv[1]),'--build'in sys.argv)
