"""只做设计数学核查。不运行任务或模型，不读工程、提示、标签、回答或用户设置。"""
from pathlib import Path
from math import comb, fsum
from itertools import permutations, product
from collections import Counter
import argparse, json, random

ROOT=Path(__file__).resolve().parent
def truth_table():
    bits=(0,1)
    cells=list(product(bits,bits))
    y=[int(h==d) for h,d in cells]   # 1=替换, 0=保留
    def perf(one_index):
        out=[]
        for f in product(bits, repeat=2):
            pred=[f[x[one_index]] for x in cells]
            out.append(sum(a==b for a,b in zip(y,pred)))
            assert all(sum(y[i]==pred[i] for i,x in enumerate(cells) if x[one_index]==k)==1 for k in bits)
        return out
    byhistory,byupdate=perf(0),perf(1)
    assert set(byhistory+byupdate)=={2}
    observed=sum(int(h==d)==t for (h,d),t in zip(cells,y))
    assert observed==4
    return {'rows_are_active_permit_columns_are_revocations':[y[:2],y[2:]],
            'number_correct_out_of_four':{'current_only_four_rules':byupdate,
                                          'history_only_four_rules':byhistory,
                                          'lookup_active_permit_then_compare':observed},
            'max_current_only_pair_success_given_identical_deterministic_outputs':0,
            'min_sign_p_all_four_independent_blocks_won':1/16}
def pilot():
    # 先固定因素顺序，再平衡六种臂序。不含真实项目身份。正式随机化用封存新种子。
    rng=random.Random(22122026)
    arms='GJS'
    orders=[list(x) for x in permutations(arms)]*2+[['G','J','S'],['S','G','J'],['J','S','G'],['S','J','G']]
    rng.shuffle(orders)
    plan=[]
    for b in range(4):
        cells=list(product((0,1),repeat=2))
        rng.shuffle(cells)
        for h,d in cells:
            plan.append({'block':b+1,'history':h,'event':d,'arm_order':orders[len(plan)]})
    totals=Counter(''.join(v['arm_order']) for v in plan)
    position={a:[sum(v['arm_order'][k]==a for v in plan) for k in range(3)] for a in arms}
    assert all(sorted(p)==[5,5,6] for p in position.values())
    assert sorted(totals.values())==[2,2,3,3,3,3]
    assert len({(v['block'],v['history'],v['event'],a) for v in plan for a in v['arm_order']})==48
    return {'header':'design slots only, NOT observed responses or permissions',
            'stage_decisions':[12,36],'all_decisions':48,'if_l_added_before_start':64,
            'max_front_calls_at_two_per_decision':96,'order_totals':dict(totals),
            'position_counts':position,'illustrative_assignment':plan}
def matched_checks():
    # 直接按整数尾部相加，独立于评审稿中功效递推。固定 q=3/10。
    ref=json.loads((ROOT/'任务与统计'/'assumptions.json').read_text())
    rows=[r for r in ref['power_rows'] if r['discordance']==.3 and r['delta'] in (.10,.15,.20)]
    nmax=250
    k=[]
    for m in range(nmax+1):
        cutoff=m+1
        tail=0
        for w in range(m,-1,-1):
            tail+=comb(m,w)
            if 40*tail<=2**m:
                cutoff=w
            else:
                break
        k.append(cutoff)
    assert k[:6]==[1,2,3,4,5,6] and k[6]==6
    output=[]
    for row in rows:
        delta=row['delta']
        # q=.30；P(独赢 | 有分歧) = (0.30 + delta) / 0.60
        a,b=30+round(delta*100),60
        conditional=[sum(comb(m,w)*a**w*(b-a)**(m-w) for w in range(k[m],m+1))/b**m for m in range(nmax+1)]
        power=[fsum(comb(n,m)*3**m*7**(n-m)/10**n*conditional[m] for m in range(n+1)) for n in range(nmax+1)]
        first=next(i for i,v in enumerate(power) if v>=.80)
        assert first==row['first_n80']
        for i in (12,24,59,80):
            assert round(power[i],6)==row['power'][str(i)]
        output.append({'net_delta':delta,'first_n80':first,
                       'power':{str(i):round(power[i],8) for i in sorted({12,24,59,80,first-1,first})}})
    return {'test':'paired binary exact one-sided 0.025, first N at 80 percent. Not a multi-cell result',
            'assumed_discordance':.30, 'power_sensitivity':output}
def check_data():
    dc=json.loads((ROOT/'dc_counts.json').read_text())
    chain=json.loads((ROOT/'任务与统计'/'chains_unique_counts.json').read_text())
    ses=json.loads((ROOT/'任务与统计'/'session_counts.json').read_text())
    rep=dc['domain_task_multiplicity']
    assert sum(int(x)*n for x,n in rep.items())==sum(dc['domains'].values())==sum(dc['types'].values())==800
    assert sum(rep.values())==dc['domain_task_texts']==dc['task_texts']==363
    assert (chain['n_sequences'],chain['n_issue_positions'],chain['n_distinct_issue_ids'],chain['n_repos'])==(213,956,661,80)
    assert (ses['no_image_field_ge_3_prior']['tasks'],ses['no_image_field_ge_3_prior']['user_labels'])==(73,52)
    return {'dc_task_texts_seen_more_than_once':sum(rep.values())-rep['1'],
            'dc_pairs_from_repeated_task_text':800-rep['1'],
            'chain_issue_positions_minus_issue_ids':chain['n_issue_positions']-chain['n_distinct_issue_ids'],
            'confirmed_eligible_projects':None}
def checks():
    result={'status':'design only, no treatment or benchmark executed',
            'identifiability':truth_table(),'pilot':pilot(),'power':matched_checks(),'metadata':check_data()}
    return result
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    path=ROOT/'设计核验.json'
    result=checks()
    if args.write: path.write_text(json.dumps(result,indent=2)+'\n')
    else: assert result==json.loads(path.read_text())
    del result['pilot']['illustrative_assignment']
    print(json.dumps(result,indent=2))

