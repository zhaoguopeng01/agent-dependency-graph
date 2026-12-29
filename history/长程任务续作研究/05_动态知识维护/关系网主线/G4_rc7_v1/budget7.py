from decision7 import *
def total(xs):
    return dict(n=len(xs),**{k:sum(x[k] for x in xs) for k in ('input','output','count','retries')},
           wall=round(sum(x['wall'] for x in xs),3))
def combine():
    rows=sum([finish(i)['rows'] for i in range(1,4)],[])
    spent={x['request']:x for x in rows if x['origin']=='new'}
    keep={x['request']:x for x in rows if x['origin']=='archive'}
    semantic=[read(H/f'semantic/{k}/record.json')['bill'] for k in REAL]
    old=[read(V6/f'semantic/{k}/record.json')['bill'] for k in REAL[:-1]]
    lock=read(PIN)
    actual=list(spent.values())+semantic
    receipts=[read(p) for p in H.rglob('usage.json')]
    assert len(receipts)==len({x['thread'] for x in receipts})==len(actual)==13
    assert sum(x['input']+x['output'] for x in receipts)==total(actual)['count']
    assert not list(H.rglob('unresolved.json'))
    groups={}
    for arm in ['S','F','G']:
        w=[x for x in rows if x['k'] in REAL and x['arm']==arm]
        tally=total(w)
        tally.update(passed=sum(r['passed'] for r in w),strict=sum(r['strict'] for r in w),
          package=sum(lock['jobs'][str(r['k'])][arm]['package'] for r in w),
          from_scratch=tally['count']+(total(old)['count'] if arm=='G' else 0))
        groups[arm]=tally
    return dict(groups=groups,new=total(actual),writing=total(list(spent.values())),semantic=total(semantic),
                archive_only=total(list(keep.values())),old_extraction=total(old),
                model=tr.identity(),branches=rows)
def evidence_audit():
    ans={}
    for k in REAL:
        d,_=prior(k);v=d['input'];rs=read(F/str(k)/'results.json');orig=evidence(v)
        results={}
        for a,token in rs['arms'].items():
            w=rs['unique'][token]['work']
            body=w['body']
            details=dict(input_sources=w['source_ids'],chars=len(body),body_hash=sha(body))
            if k==9:
                details.update(mentions_id=anyof(r'#\s*77',body),table='81' in body,origin_link=anyof(r'#\s*77',orig['R3.5']))
            if k in ('wrong2','wrong3'):
                details.update(note_text=orig['H'].split('\n',1)[1] in body,note_full=orig['H'] in body,ref='H' in w['source_ids'])
            results[a]=details
        ans[str(k)]=results
    return ans
if __name__=='__main__':
    data=combine();put(H/'budget.json',data);put(H/'evidence.json',evidence_audit())
    print({k:v for k,v in data.items() if k not in ('model','branches')})
