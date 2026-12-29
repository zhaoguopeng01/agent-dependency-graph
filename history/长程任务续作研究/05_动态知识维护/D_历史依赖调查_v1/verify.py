"""Local verification only. No account, new model request, or download."""
from cards3 import *
from collections import Counter
import notice3
def check_items(items):
    for key,expected in items.items():
        assert sha(ROOT/key)==expected,key
def verify(early=False):
    X=whole()
    for tag in ('gate1','gate2'):check_items(g.read(BASE/f'{tag}.json')['sha'])
    b2=g.read(BASE/'02.reader.lock.json')['spec']
    check_items(b2['config']['inputs'])
    used={};sessions=set();total=Counter();calls=Counter();ret=Counter();time=Counter();inputs=Counter();outputs=Counter()
    extractions=Counter();cited=Counter()
    for tag in 'abcef':
        frozen=BASE/f'03{tag}.read.json';cfg=g.read(frozen)['config']
        assert cfg['model']==b2['config']['model'] and cfg['limits']==[128000,16384,4096]
        check_items(cfg['files']); jobs=cfg['jobs'];last=max(q['phase']for q in jobs)
        read=notice3 if tag in 'cf' else reader
        for stage in range(1,last+1):
            qp=dfolder(tag)/f'qa{stage}.json'
            if early and not qp.exists():continue
            qa=g.read(qp)
            assert qa['lock']==sha(frozen)and not qa.get('flags')
            items=[q for q in jobs if q['phase']==stage]
            assert Counter((q['code'],sha(ROOT/q['receipt']/'observed.json'))for q in items)==Counter((m['code'],m['obs'])for m in qa['observations'])
        for q in jobs:
            p=ROOT/q['receipt'];obs=p/'observed.json'
            if early and not obs.exists():continue
            key=q['event'];x=X[key];prev=q['prior'];fp=q['sha']
            assert len(set(prev))==len(prev)and all(X[i]['project']==x['project']and X[i]['j']<x['j']and X[i]['ts']<=x['ts']for i in prev)
            if p in used:
                assert used[p]==(fp,key,prev,q['packet'])
                continue
            pack=packet(x,[X[i]for i in prev])
            assert fp==read.fingerprint(pack)==g.sha(g.fmt(g.read(p/'request.json'))),p
            z=g.read(obs);u=z['usage'];ans=z['answer']
            assert fp==u['request_sha256']==z['req']
            assert not z['unknown'] and not z['no_result'] and not z['over'] and z['packet']==q['packet']<=16384
            assert u['input']+u['output']==z['total']<=128000 and z['word_count']<=4096
            assert u['stop']=='stop' and u['window']==475000 and u['thread'] and u['thread'] not in sessions
            assert key in ans['sources'] and set(ans['sources'])<={key,*prev}
            assert not ans.get('manifest') or ans['manifest']in {key,*prev}
            (raw,)=p.glob('try*/answer.json')
            assert g.read(raw)['raw']['audit']['binary_sha256']==cfg['model']['client']
            sessions.add(u['thread']);used[p]=(fp,key,prev,q['packet'])
            a='2' if B2 in p.parents else tag
            total[a]+=z['total'];calls[a]+=1;ret[a]+=u['retries'];time[a]+=u['wall']
            inputs[a]+=u['input'];outputs[a]+=u['output'];extractions[a]+=len(prev);cited[a]+=len(ans['sources'])
        if not early:
            assert qa['spent']==dict(actual=total[tag],real=calls[tag])
            if tag in 'abc':
                grades=readcsv(dfolder(tag)/'graded.csv')
                assert len(grades)==len(jobs)
                for job,row in zip(jobs,grades):
                    assert row['code']==job['code'] and row['method']==job['method']
                    assert int(row['cost'])==g.read(ROOT/job['receipt']/'observed.json')['total']
    assert set(oldpaths().values())<=set(used)
    assert all(used[path][0]==fp for fp,path in oldpaths().items())
    assert total['2']==g.read(B2/'total.json')['actual']
    if not early:
        assert calls==dict(zip('2abcef',[53,44,138,120,5,23])),calls
        assert set(used)=={p.parent for p in OUT.rglob('observed.json')}
        assert len({v[0]for v in used.values()})==len(used)
        assert len(sessions)==sum(calls.values())
        output=[dict(batch=k,calls=calls[k],inputs=inputs[k],outputs=outputs[k],tokens=total[k],retries=ret[k],elapsed_sum=round(time[k],3),historical_instances=extractions[k],source_entries=cited[k])for k in '2abcef']
        save_csv(B3/'accounting.csv',output)
    print('OK',calls,total,'distinct',len(used),'tokens',sum(total.values()),'retries',sum(ret.values()))
if __name__=='__main__':verify('--partial'in sys.argv)
