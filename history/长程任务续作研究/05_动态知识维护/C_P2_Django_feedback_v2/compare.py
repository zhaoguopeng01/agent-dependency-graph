"""Descriptive paired accounting. The old post-hoc completions never count as main results."""
from feedback_run import *
def compare(save=False):
    prior=g.read(ROOT/'prior.json')
    rows=[x for i in [1,2]for x in g.read(ROOT/f'ratings_{i}.json')['rows']]
    all_={}
    for a in ARMS+['all']:
        xs=[z for z in rows if z['arm']==a or a=='all']
        old=[prior['main'][tag][b]for tag in ('T1','T2')for b in ARMS if b==a or a=='all']
        diagnostic=[prior['diagnostic'][tag][b]for tag in ('T1','T2')for b in ARMS if b==a or a=='all']
        agg={k:sum(x[k]for x in xs)for k in ['V','A','joint','candidateV','calls','input','output','reason','cached','total','maint','reader','initial_cost','reselect','sources','retries','issued']}
        agg.update(previous_total=sum(x['total']for x in old),previous_maint=sum(x['maint']for x in old),
          previous_V=sum(x['V']for x in old),previous_A=sum(x['A']for x in old),
          previous_diagnostic_reader=sum(z['reader']for z in diagnostic),
          old_extra_issued=sum(z['issued']for z in diagnostic),old_extra_A=sum(bool(z['A'])for z in diagnostic),
          wall=round(sum(x['wall']for x in xs),2),n=len(xs),reselected=sum(x['reselect']>0 for x in xs),
          valid_first=sum(x['initial']is not None and x['initial']<=PACK for x in xs),
          syntax=sum(len(x['syntax'])for x in xs),syntax_failures=sum(not z['ok']for x in xs for z in x['syntax']))
        assert agg['initial_cost']+agg['reselect']+agg['reader']==agg['total']==agg['input']+agg['output']
        all_[a]=agg
    for a,agg in all_.items():
        print(a,[agg[x]for x in ['valid_first','V','A','calls','maint','reader','total','previous_maint','previous_diagnostic_reader']])
    stable(ROOT/'comparison.json',all_,save)
    return all_
if __name__=='__main__':compare('--build'in sys.argv)
