"""Descriptive cost decomposition. No different inputs or deployment counterfactuals are scored."""
from metrics_s import *
def compare():
    data=read(P/'method/results.json')
    rolled={}
    common=[int(t) for t,items in data['period'].items() if all(y['status']=='submitted' for y in items.values())]
    groups=dict(full=[1,2,3,4,5,6],updates=[2,3,4,5,6],common=common,after_adjustment=[3,4,5,6],direct_continuations=[4,5,6],last_batch=[5,6])
    prior=[t for t in range(2,7) if all(table(t-1,m)['status']=='submitted' and table(t,m)['status']=='submitted' for m in ARMS)]
    assert groups['direct_continuations']==prior
    for name,ts in groups.items():
        h,g,r=[totals([c for t in ts for c in table(t,m)['model']]) for m in ('H','G','R')]
        eq=h==g;cost=g['maintenance'];diff=r['writer']-g['writer']
        assert cost-diff==g['total']-r['total']
        rolled[name]=dict(periods=ts,actual_H_G_cost_equal=eq,R=r['total'],G=g['total'],G_maintenance=cost,
             G_writer=g['writer'],remaining_at_parity=diff,remaining_at_20pct=(r['total']*4)//5-g['writer'],
             percent_over_R=round(100*(g['total']/r['total']-1),4),remaining_share_pct=round(100*diff/cost,4),
             less_writer_pct=round(100*diff/r['writer'],4),extra_total=cost-diff)
    pages=[]
    for t in range(1,7):
        m='G';calls=table(t,m)['model']
        extracts=[x for x in calls if x['role']=='extract'];writes=[x for x in calls if x['role']=='write']
        def overlap(lst):
            if len(lst)<2:return dict(turns=len(lst),prefix_tokens=0,repeated_prefix_tokens=0)
            from os.path import commonprefix
            prompts=[read(stage(t)/'calls'/x['key']/'request.json')['messages'][0]['content'] for x in lst]
            prefix=commonprefix(prompts)
            return dict(turns=len(lst),prefix_tokens=tokens(prefix),repeated_prefix_tokens=(len(lst)-1)*tokens(prefix))
        pages.append(dict(t=t,G_maintenance=overlap(extracts),G_writer=overlap(writes),
              R_writer=overlap(table(t,'R')['model'])))
    return dict(cohorts=rolled,common_prefix=pages)
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect')
    d=compare()
    check(P/'method/cost_decomposition.json',d,sys.argv[1]=='save')
    print('estimated recurrent user-prefix tokens in ledger extraction',sum(x['G_maintenance']['repeated_prefix_tokens'] for x in d['common_prefix']))
