"""Offline reconciliation from individual consumption records and original release/schedule reconstruction."""
from pathlib import Path
import csv,hashlib,json,sys,math
from collections import Counter
from sol_review_notes import findings
root=Path(__file__).resolve().parent
folder=root/'sol-first'
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def tie(a,b):
    assert math.isclose(a,b,rel_tol=1e-11,abs_tol=.000001),(a,b)
def verify(last):
    qs=root/'paused-local/subjects-paused.json'
    assert h(qs)=='5365a78a3909f25ecc4552a89509fc35360492654140353d7c04b30621d30218'
    files=load(qs)['files']
    assert set(files)=={str(p.relative_to(root)) for p in (root/'runs/Q').rglob('*') if p.is_file()}
    assert all(h(root/q)==v for q,v in files.items())
    assert not list((root/'masked').glob('*/Q/*/reading.json'))
    total=Counter();core=Counter();B=Counter();M=Counter()
    truth=load(root/'assessment/replication.json')
    aux=Counter();review=[];pts=Counter();inputs=[];changed=0;turns=0;chain=None
    audited=[]
    for n in range(1,last+1):
        d=folder/str(n);f=d/'checked.json'
        checked=load(f);ordered=load(d/'index-private.json')
        anon={r['token']:r for r in load(d/'anonymous.json')}
        assert checked['previous']==chain and h(d/'anonymous.json')==checked['anonymous']
        assert checked['subjects']==h(d/'index-private.json')
        chain=h(f)
        for c in [f'S{n:02d}',f'T{n:02d}']:
            start=root/'runs/G'/c
            done={q.parent.name for q in start.glob('*/final.json')}
            assert done=={q['key'] for q in ordered if q['code']==c}
            assert len(done)==(18 if n==1 else 7)
            for i in (1,2,3):
                a=truth[c][i];b=truth[c][i-1]
                changed+=sum(a[u]!=b[u] for u in a);turns+=a!=b
            for key in sorted(done):
                loc=start/key;p=loc/'final.json';i=int(key[-1])
                x=load(p)
                t=next(q for q in ordered if (q['code'],q['key'])==(c,key))
                assert t['sha256']==h(p)
                tag=t['token'];r=anon[tag];y=checked['fields'][tag]['eligible']
                assert r['ref']==truth[c][i] and r['status']==x['status']
                if y:assert x['status']=='done' and r['file']['observed']==truth[c][i]
                alerts,metrics=findings(r)
                if alerts:review.append((tag,alerts))
                aux.update(metrics)
                stats=Counter(n=1)
                for q in sorted(loc.glob('step*/usage.json')):
                    pay=load(q);stats.update({k:pay[k] for k in ('input','output','reason','cached','wall','retries')})
                    stats.update(calls=1,total=pay['input']+pay['output'])
                assert stats['calls']==x['steps']
                for k in ('input','output','reason','cached','wall','retries','total'):tie(stats[k],t['cost'][k])
                total.update(stats)
                if key=='I0' or key[0] in 'BM' and len(key)==2:
                    core.update(stats)
                    if key[0]!='M':B.update(stats)
                    if key[0]!='B':M.update(stats)
                    pts[key[0],y]+=1
                if r['review']:assert checked['fields'][tag]['note']!='核心字段一致'
                audited.append(dict(code=c,key=key,token=tag,sha=h(p),calls=stats['calls']))
    print('records and paused files intact',total['n'],len(files),'changed actions and turns',changed,turns)
    print('checked screens',dict(pts),'supplemental checks',dict(aux),'flags',review[:10])
    if last==6:
        assert changed==73 and turns==27
        s=load(folder/'analysis/screen-summary.json')
        assert s['chain']==chain
        for computed,reported in [(total,s['actual_all']),(core,s['actual_core']),(B,s['all']['B']['cost']),(M,s['all']['M']['cost'])]:
            for k,v in computed.items():tie(v,reported[k])
        for method in 'BM':
            assert pts[method,True]==s['all'][method]['screen']['yes']
        assert len(audited)==106 and core['n']==84 and B['n']==M['n']==48
        with (folder/'analysis/projects.csv').open(encoding='utf-8-sig') as f:table=list(csv.reader(f))[1:]
        assert len(table)==12 and len({r[0] for r in table})==12
        assert sum(int(r[10]) for r in table)==B['total'] and sum(int(r[11]) for r in table)==M['total']
        assert abs(sum(float(r[13]) for r in table)-B['wall'])<.007
        assert abs(sum(float(r[14]) for r in table)-M['wall'])<.007
        for j in ['all_full','all_last']:
            a=load(folder/'state-only-comparison.json')['s'][j]
            assert a['n']==216 and a['changed']==73 and a['wrong']==0 and a['passed']==a['tasks']==36
        assert load(folder/'state-only-limited-input.json')['passed']==36
        print('cross-check passed with request-level usage and counterpart CSV',total['calls'],total['total'],round(total['wall'],3))
if __name__=='__main__':verify(int(sys.argv[1]))
