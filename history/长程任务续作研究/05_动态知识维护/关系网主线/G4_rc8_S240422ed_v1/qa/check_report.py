"""Recompute important published table cells and risk claims, using only the final records."""
from pathlib import Path
import json,sys,hashlib,re
P=Path(__file__).resolve().parents[1]
def read(n):return json.loads((P/n).read_bytes())
def text(n):return (P/n).read_text()
def verify():
    record=read('method/results.json')
    display=read('method/packing.json')['results'][::2]
    risk=read('method/display_risk.json')[::2]
    main=text('00_阶段把关.md')
    evidence=text('01_从依据到行动.md')
    cost=text('02_交接成本与空间.md')
    active=0
    totals=[0,0,0,0]
    for key,period in record['period'].items():
        t=int(key)
        g,h,r=[period[k] for k in ['G','H','R']]
        assert all(g[k]==h[k] for k in ('status','V','A','F','total','initial','va','aa','writer','maintenance'))
        fields=[r['initial'],g['initial'],r['total'],g['maintenance'],g['writer'],g['total'],record['actual'][key]['total']]
        assert '|T'+key+'|'+'|'.join(f'{x:,}' for x in fields)+'|' in cost
        q=record['mechanism'][key]
        assert q['bound_full_scan_equal'] and q['checks']['same_calls']
        assert q['checks']['graph_table_is_flat'] and q['new_lines_beyond_scan']==q['changed_inherited_roots']==q['changed_terminal_actions']==[]
        if t!=2:
            assert q['checks']['same_request'] and q['checks']['same_delivery']
            assert read(f'judge/B{(t+1)//2}/diagnostic{t}.json')['trace']['same_input']
            link=[q[k] for k in ['records','with_requirements','proof_pairs','graph_lines','prior_scan']]+[0]
            assert '|T'+key+'|'+'|'.join(map(str,link))+'|' in evidence,link
            active+=1
        assert [r['V'],g['V'],r['A'],g['A']]==([1,0,0,0] if t==2 else [1,1,1,1])
        if t==6:assert all(x['F'] for x in period.values())
        for m in 'GH':
            if t>=3:assert read(f'runs/T{key}/{m}/handoff.json')['incomplete']==False
        d=read(f'method/access{t}.json')
        assert d[1]['exact']==d[2]['exact']
        if t==6:
            assert all(x['extraction'] and not x['initial'] and x['tool_first_visible_turn']==2 for x in d[2]['exact']['36328']['lines'].values())
            assert all(x['initial'] for x in d[0]['exact']['36328']['lines'].values())
    assert active==5
    for d in display:
        t=d['t']
        if not d['initial']:continue
        pairs=[f"{d['actual'][k]} → {d['filtered'][k]}" for k in ['ledger_count','count_lines','count_tracked']]
        assert '|T'+str(t)+'|'+'|'.join(pairs)+f"|{len(d['lost']['ledger'])}|" in cost
        assert not d['lost']['lines'] and not d['lost']['tracked']
        if t>=3:
            counts=[s['count_tracked'] for s in [d['actual'],d['filtered'],d['direct']]]
            for i,n in enumerate(counts):totals[i]+=n
            v=read(f'method/access{t}.json')[0]
            totals[3]+=sum(len(s['lines']) for s in v['exact'].values())
    assert totals==[61,71,66,72],totals
    assert set(risk[-1]['disappeared'])=={'0.0658','21.08','22.56','21.01','21.4'}
    assert risk[-2]['disappeared']==['0.0658']
    g=record['groups']['all']['G'];r=record['groups']['all']['R']
    assert f"{g['total']-r['total']:,}" in main and f"{(g['total']/r['total']-1)*100:.1f}%" in main
    assert record['paid']['total']==851985 and record['including_preflight']==868463
    assert record['independent']==1403742
    assert record['paid']['calls']==35 and record['paid']['retries']==0
    for k in ('V','A'):
        assert sum(d[k+' total'] for d in record['ratings'])==sum(d[k+' agreement'] for d in record['ratings'])==12
    assert sum(q['graph_lines'] for q in record['mechanism'].values())==36
    assert sum(q['prior_scan'] for k,q in record['mechanism'].items() if k not in ('1','2'))==46
    for arm in 'GH':
        k=read('method/anchors.json')['views'][arm]
        assert [k[v] for v in ('events','proposals','demoted','positions_volume','whole_doc_volume')]==[9,99,4,2040,5242]
        assert k['causes']['same_key_verified_positions']==3
    for t,j in [(4,8),(5,7)]:
        assert '5.2″' in text(f'runs/T{t}/R/files/record.md').splitlines()[j-1]
    s=read('method/same_history.json')[-1]
    assert s['m']=='G' and s['t']==6 and s['direct']==16286 and s['exact_old']=={'real':[],'direct':[12,13,14,15]}
    assert s['exact_correction']['direct'] and len(s['exact_new']['direct'])==4
    for m in ('G','H','R'):
        assert '2460426.590' in text(f'runs/T6/{m}/files/record.md')
    for p in P.rglob('*.md'):
        if 'runs' in p.parts:continue
        for target,number in re.findall(r'\]\(([^)#\n]+)#L(\d+)\)',p.read_text()):
            if target.startswith(('https://','http://')):continue
            assert len((p.parent/target).read_text().splitlines())>=int(number),(p,target,number)
    q=[s[2:] for s in (P.parents[2]/'README.md').read_text().splitlines() if s.startswith('> ')]
    assert len(q)==1 and hashlib.sha256(q[0].encode()).hexdigest()=='a6699fb813d0c822d64d84b45eb1d1bafa0267d83dc962ee10b8193fc3864f72'
    print('methods, arrivals, eligibility, outcome tables, disclosure counts, source locations and restored paths agree')
if __name__=='__main__':
    assert __debug__
    verify()
