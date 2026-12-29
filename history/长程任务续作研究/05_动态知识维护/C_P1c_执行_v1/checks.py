"""Independent scores and signoff of a frozen batch. No model calls."""
from runner import *
def collect(w,decisions):
    records=g.read(P/f'audit_{w}.json')['entries']
    keys={r['code']for r in records}
    grades=[g.read(P/f'reviews/{w}_{role}.json') for role in ['alpha','beta']]
    for j in grades:
        assert keys==set(j)
    assert set(decisions)<=keys
    def valid(x):
        return all(type(x[k])is bool for k in ('V','A')) and type(x['reason']) is str and (all(x[k] for k in ('V','A')) or x['reason'].strip())
    for r in records:
        key=r['code']
        a,b=(j[key]for j in grades)
        assert valid(a) and valid(b)
        if any(a[k]!=b[k] for k in ('V','A')):assert key in decisions,key
        if key in decisions:assert valid(decisions[key]) and decisions[key]['reason'].strip()
        rec=decisions.get(key,a)
        r.update(rec,batch=w,VA=rec['V'] and rec['A'],agreeV=a['V']==b['V'],agreeA=a['A']==b['A'])
    return records
def preview(w):
    a,b=[g.read(P/f'reviews/{w}_{role}.json') for role in ['alpha','beta']]
    for r in g.read(P/f'audit_{w}.json')['entries']:
        k=r['code']
        if any(not s[k]['V'] or not s[k]['A'] or s[k]['reason'] for s in [a,b]) or r['pred']!=r['expected'] or not r['refs'] or not r['citation']:
            print(r['case'],r['time'],r['arm'],r['pred'],r['expected'],r['refs'],r['citation'],k,a[k],b[k])
def sign(w,decisions,reason):
    rows=collect(w,decisions)
    g.put(P/f'reviews/{w}_decisions.json',decisions)
    files=[f'blind_{w}.json','checks.py']+[f'reviews/{w}_{role}.json'for role in ('alpha','beta','decisions')]
    g.put(P/f'approved_{w}.json',dict(utc=g.utc(),lock=sha(P/'lock.json'),verified=sha(P/f'audit_{w}.json'),
        ok=True,files={k:sha(P/k)for k in files},reason=reason))
    print(w,len(rows),'records checked')
def verified(w):
    v=g.read(P/f'approved_{w}.json')
    assert v['ok'] and v['lock']==sha(P/'lock.json') and v['verified']==sha(P/f'audit_{w}.json')
    assert all(sha(P/k)==val for k,val in v['files'].items())
    return collect(w,g.read(P/f'reviews/{w}_decisions.json'))
if __name__=='__main__':preview(sys.argv[1])
