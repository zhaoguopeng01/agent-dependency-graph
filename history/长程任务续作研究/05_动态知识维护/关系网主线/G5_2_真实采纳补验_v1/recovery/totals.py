"""Independent post-close accounting across the original and recovery books.
Every attempt gets its own line. Match ids within ledgers and response hashes
globally, with one reservation at a time and no overlapping model sessions.
"""
from pathlib import Path
import json,sys
from collections import Counter
from datetime import datetime
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import drive as run
from client import H,get,sha,prior
import analyze52 as an
def meter(dirs):
    before=H/'proof/04'
    parts=[('pair01-A',before/'pair01','A'),('pair02-A',before/'pair02','A'),
           ('pair02-D',before/'pair02','D'),('pair03-initial-A',run.P,'A')]
    for d in dirs:
        a=get(d/'start.json')['arm']
        parts.append((d.name,d,a))
    check=an.account(prior.OLD,{k:get(before/f'pair02/{k}.json') for k in 'AD'},with_interruption=True)
    assert check['fee']['total']==67622550
    parts_ledger=[prior.OLD]*3+[run.OLD3]+[d/'budget.jsonl' for d in dirs]
    paid=Counter();count=Counter();active=Counter();newn=Counter()
    seen=set();seen_ids=set();last=None;peak=0;out={};all_tokens=Counter()
    for idx,((name,folder,a),book) in enumerate(zip(parts,parts_ledger,strict=True)):
        doc=get(folder/(a+'.json'))
        assert doc['arm']==a and all(x['code']==0 for x in doc['exits'])
        if idx:assert doc['cleanup'] is True
        else:assert 'cleanup' not in doc and len(doc['exits'])==3
        assert all(not t.get('billing_id') for t in doc['requests'][:doc['main_from']])
        foreground=doc['requests'][doc['main_from']:]
        rows=[q for q in foreground if 'billing_id' in q]
        assert rows==foreground[:len(rows)]
        assert len(foreground)-len(rows)==int(name=='runD1')
        if name=='runD1':
            last_local=foreground[-1]
            assert doc.get('stopped') and last_local['forward']['bytes']==190174
            assert not any(k in last_local for k in ['usage','billing_id','actions','done','visible_output'])
        ledger=run.listed(book)
        assert len(ledger)%2==0
        charge=Counter()
        if idx>=3:
            unit=an.account(book,{a:dict(doc,requests=doc['requests'][:doc['main_from']]+rows)})
            assert unit['fee']['unresolved']==0
        else:unit=check
        for j,e in enumerate(rows):
            n=e['billing_id']
            assert (book,n) not in seen_ids
            seen_ids.add((book,n))
            t,u=ledger[2*n-2:2*n]
            assert t['event']=='reserve' and u['event']=='finish'
            assert t['arm']==u['arm']==a and t['id']==u['id']==n
            assert t['index']==u['index']==j+(3 if idx==1 else 0)
            assert t['sha']==e['forward']['wire_sha'] and t['bytes']==e['forward']['bytes']<=190000
            start,end=[datetime.fromisoformat(h['utc']) for h in (t,u)]
            assert start<=end and (last is None or last<=start)
            last=end
            assert u['response'] not in seen
            seen.add(u['response'])
            usage=u['usage']
            assert u['status']=='completed' and u['model']=='gpt-5.4-mini-2026-03-17'
            assert u['tier'] in (None,'default') and usage==e['usage']
            assert e['request']['reasoning']['effort']=='medium'
            native=usage['input_tokens'];cached=usage['input_tokens_details']['cached_tokens']
            output=usage['output_tokens'];reasoning=usage['output_tokens_details']['reasoning_tokens']
            assert 0<=cached<=native and 0<=reasoning<=output<=3072
            assert usage['total_tokens']==native+output
            bill=750*native-675*cached+4500*output
            assert bill==u['charge'] and bill<=t['max']==(t['bytes']+32768)*750+3072*4500
            assert paid[a]+t['max']<=1_500_000_000
            if idx in (1,2):assert charge['nanoUSD']+t['max']<=1488559800 and j<21
            if idx>=3:
                assert active[a]+t['max']<=1439073450 and newn[a]<21
                active[a]+=bill;newn[a]+=1
            peak=max(peak,sum(paid.values())+t['max'])
            assert peak<=3000000000
            paid[a]+=bill;count[a]+=1
            charge.update(input=native,cached=cached,output=output,reasoning=reasoning,total=native+output,turn_requests=1,nanoUSD=bill)
        assert dict(charge)==unit['interrupted_A' if idx==0 else a]
        all_tokens.update(charge)
        out[name]=dict(arm=a,run=folder.relative_to(H).as_posix(),record=sha(folder/(a+'.json')),book=sha(book),**dict(charge),
            interrupted=bool(doc.get('stopped')),submissions=len(doc['records']),cumulative_nanoUSD=sum(paid.values()))
    assert len(seen_ids)*2==sum(len(run.listed(b)) for b in set(parts_ledger))
    assert sum(paid.values())==all_tokens['nanoUSD']
    assert len(seen)==sum(count.values())==all_tokens['turn_requests']
    assert out['pair03-initial-A']['cumulative_nanoUSD']==73697550
    assert all(newn[k]<=21 for k in 'AD')
    return dict(attempts=out,paid_by_arm_nanoUSD=dict(paid),all_requests=dict(count),totals=dict(all_tokens),
        pair03_requests=dict(newn),pair03_spent_nanoUSD=dict(active),peak_with_reservation=peak,
        remaining_nanoUSD=3_000_000_000-sum(paid.values()),unresolved=0)

