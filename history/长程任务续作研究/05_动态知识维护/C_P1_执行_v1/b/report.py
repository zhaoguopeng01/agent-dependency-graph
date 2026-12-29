"""Offline paired reporting. Source side, handoff and action are separate."""
from experiment import *
from collections import Counter
def grades(b):
    records=g.read(P/f'audit{b}.json')['records']
    ids={r['code']for r in records}
    ratings=[g.read(P/'reviews'/f'{b}_{r}.json')for r in ('alpha','beta')]
    for rating in ratings:
        assert set(rating)==ids
        assert all(type(row[k])==bool for row in rating.values()for k in ('V','A'))
    decisions=g.read(P/'reviews'/f'{b}_decisions.json')
    assert set(decisions)<=ids
    disagreements=[]
    for r in records:
        key=r['code']
        for k in ['V','A']:
            a,c=[v[key][k] for v in ratings]
            r[k+'_agree']=(a==c)
            if a!=c:disagreements.append([key,k])
            if key not in decisions:
                assert a==c,(key,k)
                r[k]=a and r['valid']
            else:
                assert decisions[key]['reason'].strip()
                r[k]=decisions[key][k] and r['valid']
        assert not r['A'] or r['action_ok'],r
        r['VA']=r['V'] and r['A']
        r['no_read_ok']=r['V'] and not r['reread']
    return records
def summarize(rows):
    out={}
    for m in METHODS:
        a=[z for z in rows if z['method']==m]
        updates=[z for z in a if z['t']]
        b=[z for z in a if not z['t']]
        counts=Counter()
        for z in updates:
            for k in ('V','A','in_packet','action_ok','VA','V_agree','A_agree','reader_refs','cite_ok','no_read_ok'):
                counts[k]+=int(z[k])
            counts['read_old']+=int(bool(z['reread']))
            counts['read_docs']+=len(z['reread'])
            counts['delivered_docs']+=len(z['ids'])
            counts['repaired']+=int(z['A'] and not z['V'])
            counts['lost']+=int(z['V'] and not z['A'])
            counts['blocked']+=int(z['action']=='HOLD' and z['expected']!='HOLD')
            counts['excess']+=int(z['action']=='GO' and z['expected']!='GO')
            counts['g2mechanism']+=int(z['g2_pred']==z['expected'])
        for k in ('V','A','VA'):
            counts[k+'_pairs']=sum(all(z[k]for z in updates if z['pair']==p)for p in set(z['pair']for z in updates))
            counts[k+'_initial']=sum(z[k]for z in b)
        for tag,rs in [('initial',b),('update',updates),('all',a)]:
            counts[tag+'_tokens']=sum(z['tokens']for z in rs)
            counts[tag+'_calls']=sum(z['ncall'] for z in rs)
            usage=[u for z in rs for u in g.read(RUN/z['pair']/m/str(z['t'])/'out.json')['usage']]
            for k in ('input','output','reason','cached'):
                counts[tag+'_'+k]=sum(u[k] for u in usage)
        counts['average_path_tokens']=round((counts['update_tokens']+2*counts['initial_tokens'])/len(updates),2)
        counts['n']=len(updates)
        counts['attached_old']=sum(len(set(r['ids']) & {x['id']for x in next(v for v in g.read(BASE/'inputs.json') if v['pair']==r['pair'])['base']['docs']})for r in updates)
        out[m]=dict(counts)
    return out
if __name__=='__main__':
    i=int(sys.argv[1]);data=grades(i) if i else grades(1)+grades(2)
    s=summarize(data)
    g.put(P/f'counts{i}.json',dict(summary=s,scored=data))
    for m,z in s.items():
        print(m, {k:z[k]for k in ('n','in_packet','V','A','VA_pairs','action_ok','V_initial','A_initial','repaired','lost','read_old','all_tokens','all_calls','g2mechanism')})
    print('disagreements (V,A)',*[sum(not r[k+'_agree']for r in data)for k in ('V','A')])
    print('exceptions',[(r['pair'],r['t'],r['method'],r['V'],r['A'],r['code'])for r in data if not r['VA']])
