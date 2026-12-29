"""Blind reviewer reliability. Form the adjudication queue without exposing model or condition."""
from reading import *
from verify_delivery import inspect
from collections import defaultdict
from control import verify
def blind_id(x):
    return sha('blind-compliance-v1:'+fmt([x['stamp'],x['code'],x['i'],x['original_sha']]))[:14]
def readcheck(batch):
    verify()
    dest=MASK/str(batch)
    anon=read(dest/'pack.json')
    reads={};bills=[]
    for item in anon:
        q,sc=reader_prompt(item['domain'],item['text'])
        assert item['stamp']==sha('S3-masked-v1\n'+q)[:20]
        reads[item['stamp']]={}
        for m in 'QG':
            base=dest/m/item['stamp']
            ans,=list(base.glob('try*/answer.json'))
            assert read(base/'request.json')==request(m,q,sc,1500)
            raw,u=unwrap(m,read(ans)['raw'])
            try:d=json.loads(raw)
            except ValueError:d={}
            z=read(base/'reading.json')
            assert d==z
            assert all(read(base/'usage.json')[k]==v for k,v in u.items())
            bills.append(read(base/'usage.json'));reads[item['stamp']][m]=z
    todo={};rawlines=[];flatten=defaultdict(list)
    for x in read(dest/'index-private.json'):
        code=x['code'];i=x['i'];stamp=x['stamp']
        p=ROOT/'runs'/x['model']/code/x['key']/'final.json'
        assert sha(p.read_bytes())==x['original_sha']
        z=read(p);work=z['work'];text=brief(work,code)
        assert stamp==sha('S3-masked-v1\n'+reader_prompt(code,text)[0])[:20]
        machine=inspect(code,i,work)
        reviews=[compare(code,i,reads[stamp][m]) for m in 'QG']
        ready=[bool(z['status']=='done' and not machine['fail'] and not v['errors']) for v in reviews]
        # Send all alerts for source-level adjudication. Include systematic passes for source spot checks below.
        risk=bool(machine['fail'] or machine['review'] or not all(ready))
        bid=blind_id(x)
        data=dict(code=code,i=i,day=read(ROOT/f'cases/{code}.json')['dates'][i],registered=z['status'],signed={k:v for k,v in work.items() if k.startswith('out/')},reply=z['reply'])
        token=sha(fmt(data))[:15]
        rawlines.append(dict(**x,bid=bid,token=token,risk=risk,ready=ready,machine=machine,readers=reviews))
        note=dict(machine=machine,reading=[reads[stamp][m] for m in 'QG'],computed=reviews)
        todo[token]=data
        flatten[token].append((bid,risk,note))
    # All deliverables are available for masked audit, not only flagged negatives.
    put(dest/'blind-documents.json',{key:todo[key] for key in sorted(todo)})
    put(dest/'blind-initial-reviews.json',{key:{'flagged':any(v[1] for v in flatten[key]),**flatten[key][0][2]} for key in sorted(todo)})
    put(dest/'machine-private.json',rawlines)
    total=[r for r in rawlines if r['i']>0]
    tally=dict(batch=batch,read_requests=len(bills),unique=len(anon),documents=len(todo),flagged=len(set(r['token'] for r in rawlines if r['risk'])),
      pairs=len(total),agree=sum(a['ready'][0]==a['ready'][1] for a in total),
      note_agree=sum(bool(a['readers'][0]['errors'])==bool(a['readers'][1]['errors']) for a in total),
      cost={k:sum((v[k] or 0) for v in bills) for k in ['input','output','wall','retries']})
    put(dest/'report.json',tally)
    print(fmt(tally))
    return tally
if __name__=='__main__':readcheck(int(sys.argv[1]))
