"""Pricing arithmetic, not measured usage. No external calls. Standard tier; no cache savings assumed."""
import argparse,json,runpy
from pathlib import Path
H=Path(__file__).resolve().parent
REPORT=H/'成本情景.json'
PRICE={'input_per_million':0.75,'cache_per_million':0.075,'output_per_million':4.50}
ACCESS=runpy.run_path(str(H.parent/'科研任务/生成与发放/issue.py'))
def estimate(n,m):
    return round((3*n+18*m)/4_000_000,8)
def observed(mode,t):
    rows=ACCESS['view'](1,'Harbor',t,mode) if mode=='owned' else ACCESS['material'](1,'Harbor',6,'takeover')
    notes=[b for key,b in rows.items() if key.startswith(('inputs/','work/')) and not key.endswith(('.delta.csv','.scores.csv'))]
    return [len(notes),sum(sum(1 for l in item.splitlines() if l.strip()) for item in notes)]
# Each auxiliary call estimates reasoning tokens as part of the output.
# S = one short classification or pair verification, F = extraction, M = tree verification/repair.
PROFILES={
    'low':dict(B=[45000,3500],S=[300,100],F=[900,250],M=[2400,400],
        fixed=[8,70,30,5],owner=[18,130,100,18],tree=12),
    'central':dict(B=[95000,6000],S=[450,180],F=[1250,420],M=[4500,650],
        fixed=[20,135,180,10],owner=[38,255,480,50],tree=28),
    'stress':dict(B=[205000,14000],S=[650,350],F=[1800,850],M=[7000,1300],
        fixed=[35,240,700,20],owner=[65,440,2400,120],tree=60)}
PLAN={'S0_api':dict(A=1),'S1a_fixed':dict(R=2,F=2,G=2),'S1b_fixed':dict(R=2,F=2,G=2),
      'S2a_owner':dict(R=2,F=2,G=2,M=2),'S2b_owner':dict(R=2,F=2,G=2,M=2),
      'S2c_open_owner':dict(R=1,F=1,G=1,M=1)}
CEILING={'api':1.0,'fixed':1.5,'owner':4.0}
def unit(p,mode,arm):
    if mode=='api':
        # One aggregate compatibility batch at the planning point.
        return (50000,10000)
    bulk=1 if mode=='fixed' else 6
    n,m=(i*bulk for i in p['B'])
    if arm=='F':
        f,h,pairs,q=p[mode]
        n+=f*p['F'][0]+(h+pairs+q)*p['S'][0]
        m+=f*p['F'][1]+(h+pairs+q)*p['S'][1]
    elif arm=='M':
        n+=p['tree']*p['M'][0];m+=p['tree']*p['M'][1]
    return n,m
def make():
    r=dict(caveat='All token volumes, calls and budgets below are planning hypotheses, not a quote or a confidence interval.',
           prices=PRICE,per_unit_cap=CEILING,batches=PLAN,assumptions=PROFILES,
           public_text_file_count_and_nonblank_lines={'takeover_T06':observed('takeover',6),'owned_T08':observed('owned',8)})
    results={}
    for name,p in PROFILES.items():
        table={};tu={}
        for batch,arms in PLAN.items():
            mode=batch.split('_')[-1];u={}
            for arm,c in arms.items():
                io=unit(p,mode,arm)
                cost=estimate(*io)
                u[arm]=cost*c
                tu[mode+'_'+arm]=dict(tokens=list(io),estimated=cost,over_cap=cost>CEILING[mode])
            table[batch]=dict(before_cap=round(sum(u.values()),6),
                cap=round(CEILING[mode]*sum(arms.values()),6),
                capped_scenario=round(sum(min(CEILING[mode]*c,u[a]) for a,c in arms.items()),6))
        for batch,keys in [('first_two',['S0_api','S1a_fixed']),('all_fixed',['S1a_fixed','S1b_fixed']),
                           ('main_owned',['S2a_owner','S2b_owner']),('all_stages',list(PLAN))]:
            table[batch]={k:round(sum(table[b][k] for b in keys),6) for k in ('before_cap','cap','capped_scenario')}
        results[name]=dict(per_unit=tu,costs=table)
    r['usd']=results
    r['family_examples']={str(n):dict(central_usd=round(n*results['central']['costs']['main_owned']['before_cap']/4,6),
                                   cap_usd=n*16) for n in [20,50,100,200]}
    return r
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--write',action='store_true')
    r=make()
    if ap.parse_args().write:REPORT.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    elif r!=json.loads(REPORT.read_text()):raise ValueError('price book changed')
    for k,v in r['usd'].items():
        print(k,{x:y['estimated'] for x,y in v['per_unit'].items()})
        print(k,{x:y['before_cap'] for x,y in v['costs'].items()})
    print('Total potential reservation, not authorized:',r['usd']['central']['costs']['all_stages']['cap'])
    print(r['family_examples'])
