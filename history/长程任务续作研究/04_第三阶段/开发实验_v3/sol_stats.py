"""Offline descriptive analysis of checked Sol core fields. No paid or local inference.
No reads of the paused subjects' work. No changes to either release or primary scores.
"""
from sol_screen import ROOT,EARLY,PRIMARY,previous_ok,pathfor,sha,read,put,rule,inspect
from primary_stats import operator_summary,estimates
from support import checks
from collections import Counter
from statistics import median
import csv,io,sys,json
D=EARLY/'analysis'
METHODS='BM'
def rows(last):
    chain=previous_ok(last)
    data=[]
    for n in range(1,last+1):
        home=EARLY/str(n)
        checked=read(home/'checked.json')['fields']
        anon={r['token']:r for r in read(home/'anonymous.json')}
        index=read(home/'index-private.json')
        assert len(anon)==len(index)==len(checked)
        assert set(anon)==set(checked)=={v['token'] for v in index}
        for entry in index:
            c,k,u=[entry[x] for x in ('code','key','token')]
            p=pathfor('G',c,k);v=read(p/'final.json')
            r=anon[u];i=int(k[-1])
            assert int(c[1:])==n and (v['model'],v['code'],v['key'])==('G',c,k)
            assert r['code']==c and r['i']==i and r['status']==entry['status']==v['status']
            assert r['file']==inspect(c,i,v['work']) and r['ref']==rule(c,i)
            assert r['reply']==v['reply'] and entry['cost']==v['cost'] and entry['steps']==v['steps']
            y=checked[u]['eligible']
            assert y is not True or v['status']=='done'
            assert v['cost']['input']+v['cost']['output']==v['cost']['total']
            rv=checks(p) if k in PRIMARY and i>0 else {}
            wrong=[a for a in r['ref'] if r['ref'][a]!=r['file']['observed'].get(a)]
            data.append(dict(**entry,n=n,i=i,domain=c[0],arm=k[:-1],core=k in PRIMARY,fields=y,
               audit=checked[u]['note'],structured_fail=r['file']['fail'],structured_review=r['file']['review'],
               structured_differences=wrong,flagged=r['review'],receipts=rv,
               started=read(p/'step001/try1/start.json')['utc'],finished=v['finished'],closing=v['closing'],tools=operator_summary(p,v),
               reviews=v['review_count'],total_actions=len(r['ref']),file=str((p/'final.json').relative_to(ROOT))))
    ix={(r['code'],r['key']):r for r in data}
    assert len(ix)==len(data)==14*last+22
    for r in data:
        if not r['receipts']:continue
        prior=ix[r['code'],r['arm']+str(r['i']-1) if r['i']>1 else 'I0']
        stable=[key for key,w in r['receipts'].items() if not w['changed'] and key not in prior['structured_differences']]
        r.update(stable_correct_before=stable,damaged_stable_fields=sorted(set(stable)&set(r['structured_differences'])))
    return chain,data
def cost(data):
    roll={k:sum(r['cost'][k] for r in data) for k in ('total','input','output','reason','cached','wall','invalid','retries')}
    for k in ['ops','writes','notes_writes','notes_exists','obs_bytes','rejected_ops','warnings','client_elapsed','malformed_tokens','malformed_seconds']:
        roll[k]=sum(r['tools'][k] for r in data)
    counts=Counter()
    for r in data:counts.update(r['tools']['kinds'])
    roll.update(n=len(data),ops_by_type=dict(counts),calls=sum(r['steps'] for r in data),reviews=sum(r['reviews'] for r in data),
                closing=sum(bool(r['closing']) for r in data),status=dict(Counter(r['status'] for r in data)))
    return roll
def score(rr):
    def count(data):
        return dict(n=len(data),yes=sum(r['fields'] is True for r in data),no=sum(r['fields'] is False for r in data),unknown=sum(r['fields'] is None for r in data))
    out=count(rr)
    out.update(flags=sum(t['flagged'] for t in rr),submitted=sum(t['status']=='done' for t in rr),
        structured_diff=sum(len(t['structured_differences']) for t in rr),actions=sum(t['total_actions'] for t in rr))
    if not rr or not rr[0]['receipts']:return out
    assert all(t['receipts'] for t in rr)
    changed=[t for t in rr if any(v['changed'] for v in t['receipts'].values())]
    fields=[v for t in rr for v in t['receipts'].values()]
    def evidence(fields):
        return dict(n=len(fields),raw=sum(v['shown'] for v in fields),expanded=sum(v['equivalent'] for v in fields),
                    stronger=sum(v['strong'] for v in fields),bounded_search=sum(bool(v.get('search')) for v in fields))
    out.update(stable_opportunities=sum(len(t['stable_correct_before']) for t in rr),
        stable_damaged=sum(len(t['damaged_stable_fields']) for t in rr),
        changed=count(changed),unchanged=count([t for t in rr if t not in changed]),
        rounds=[count([t for t in rr if t['i']==i]) for i in (1,2,3)],
        evidence=evidence(fields),changed_evidence=evidence([v for v in fields if v['changed']]),
        withdrawn=evidence([v for v in fields if v['changed'] and v['mode']=='absence']))
    return out
def armrows(data,a):return [v for v in data if v['arm']==a]
def group(data):
    init=armrows(data,'I')
    codes=sorted({v['code'] for v in init})
    out={'I0':dict(cost=cost(init),screen=score(init))}
    vals={}
    for a in METHODS:
        rr=armrows(data,a)
        assert len(rr)==3*len(codes)
        vals[a]={(v['code'],v['i']):v['fields'] for v in rr}
        assert len(vals[a])==len(rr)
        out[a]=dict(cost=cost(init+rr),renewal=cost(rr),screen=score(rr),
          all_three=sum(all(vals[a][c,i] is True for i in (1,2,3)) for c in codes))
    assert vals['B'].keys()==vals['M'].keys()
    cases={k:[] for k in ['win','loss','both','neither','unknown']}
    net={c:[0,0] for c in codes}
    for c,i in sorted(vals['B']):
        b=vals['B'][c,i];m=vals['M'][c,i]
        state='unknown' if None in (m,b) else 'both' if m and b else 'neither' if not m and not b else 'win' if m else 'loss'
        cases[state].append(c+'.'+str(i))
        net[c][0]+=int(m is True)-int(b is not False)
        net[c][1]+=int(m is not False)-int(b is True)
    out['pair']=dict(points=cases,net=net,headroom=3*len(codes)-out['B']['screen']['yes'],
        net_bounds=[sum(v[i] for v in net.values()) for i in (0,1)],
        descriptive=None if cases['unknown'] else estimates(tuple(v[0] for v in net.values())))
    for name in ['cost','renewal']:
        out[name+'_ratio_change']={k:(out['M'][name][k]/out['B'][name][k]-1 if out['B'][name][k] else None)
             for k in ('total','wall','input','output','ops','calls','client_elapsed','obs_bytes','notes_writes','cached')}
    return out
def summarise(last):
    chain,data=rows(last)
    core=[v for v in data if v['core']];extra=[v for v in data if not v['core']]
    codes=sorted({r['code'] for r in core})
    subsets={'all':core,'software':[r for r in core if r['domain']=='S'],'meetings':[r for r in core if r['domain']=='T'],
        'first':[r for r in core if r['n']==1]}
    if last>1:subsets['after_first']=[r for r in core if r['n']>1]
    s={k:group(d) for k,d in subsets.items()}
    s.update(chain=chain,last=last,actual_core=cost(core),actual_extras=cost(extra),actual_all=cost(data),
             projects={c:group([r for r in core if r['code']==c]) for c in codes},
             extra={a:dict(screen=score(armrows(extra,a)),cost=cost(armrows(extra,a))) for a in sorted({r['arm'] for r in extra})})
    for key in ('total','calls','input','output'):
        assert s['actual_all'][key]==s['actual_core'][key]+s['actual_extras'][key]
        assert s['actual_core'][key]==sum(s['all'][a]['cost'][key] for a in METHODS)-s['all']['I0']['cost'][key]
    ss={}
    for field in ['total','wall','calls','input','output','ops','obs_bytes','client_elapsed']:
        vals=[g['cost_ratio_change'][field] for g in s['projects'].values()]
        loo=[(s['all']['M']['cost'][field]-p['M']['cost'][field])/(s['all']['B']['cost'][field]-p['B']['cost'][field])-1 for p in s['projects'].values()]
        ss[field]=dict(lower=sum(x<0 for x in vals),higher=sum(x>0 for x in vals),median=median(vals),mean=sum(vals)/len(vals),
                       range=[min(vals),max(vals)],loo_range=[min(loo),max(loo)],loo_by_source=dict(zip(codes,loo)))
    s['sensitivity']=ss
    return s,data
def export(s,data):
    assert s['last']==6 and len(data)==106
    put(D/'screen-summary.json',s)
    put(D/'handoffs.json',data)
    f=io.StringIO();writer=csv.writer(f)
    writer.writerow('来源编号 来源名称 领域 三次变更项数 普通通过 按交付通过 两组均通过 按交付新通过 按交付新失败 未判 普通词元 按交付词元 词元变化百分比 普通请求秒 按交付请求秒 耗时变化百分比 普通调用 按交付调用 普通变更证据 按交付变更证据 批次核验'.split())
    names={r['code']:r for r in read(ROOT/'selection.json')}
    for c,g in s['projects'].items():
        a,b=g['B'],g['M'];p=g['pair']['points'];r=g['cost_ratio_change']
        def ev(t):
            v=t['screen']['changed_evidence']
            return f"{v['expanded']}/{v['n']}"
        writer.writerow([c,names[c]['name'],'软件' if c[0]=='S' else '会务','、'.join(map(str,names[c]['changed_units'])),
           a['screen']['yes'],b['screen']['yes'],len(p['both']),len(p['win']),len(p['loss']),len(p['unknown']),
           a['cost']['total'],b['cost']['total'],round(100*r['total'],3),round(a['cost']['wall'],3),round(b['cost']['wall'],3),round(100*r['wall'],3),
           a['cost']['calls'],b['cost']['calls'],ev(a),ev(b),f'../{int(c[1:])}/checked.json'])
    path=D/'projects.csv';raw=f.getvalue().encode('utf-8-sig')
    if path.exists():assert path.read_bytes()==raw
    else:path.write_bytes(raw)
    print('Verified and saved',s['chain'],len(data))
if __name__=='__main__':
    limit=int(sys.argv[1]);s,data=summarise(limit)
    for t in ['all','software','meetings','after_first']:
        if t not in s:continue
        g=s[t]
        print(t,[(k,g[k]['screen']['yes'],g[k]['screen']['n'],g[k]['cost']['total'],round(g[k]['cost']['wall'],1),g[k]['cost']['calls'],g[k]['screen']['changed_evidence']) for k in METHODS])
    if 'export' in sys.argv[2:]:export(s,data)
