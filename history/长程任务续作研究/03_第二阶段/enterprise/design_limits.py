"""Descriptive hindsight coverage of fixed answers and sensitivity to independent sample size.
These results are not held-out selection accuracies or claims about other pipelines.
"""
from independent import read,save
import numpy as np
from scipy.stats import binom
def coverage():
    data=read('analysis/items.json')+read('reminder/items.json')
    ix={(r['id'],r['arm']):r for r in data}
    variants=[['full'],['full','reminder'],['full','fresh'],['full','repeat'],
              ['full','fresh','repeat','reminder'],['full','evidence'],['full','fresh','repeat','reminder','evidence']]
    result={}
    for g in ('update','process'):
        keys=[k for k,v in sorted(read('assessment/key.json').items())if v['family']==g]
        event={}
        for arms in variants:
            selected=[k for k in keys if any(ix[k,a]['ok']for a in arms)]
            event['+'.join(arms)]=dict(n=len(keys),observed=len(selected),
                additional=[k for k in selected if not ix[k,'full']['ok']],
                never_passed=[k for k in keys if k not in selected])
        result[g]=event
    return result
def sizes(win,loss,alpha=.05,stop=1100):
    # If d pairs disagree, wins|d ~ Binomial(d,win/(win+loss)).
    # Count a positive finding only if observed wins exceed losses.
    d=np.arange(stop+1)
    # k is the largest loss count with two-sided P<=alpha under the equality null.
    cut=binom.ppf(alpha/2,d,.5).astype(int)
    cut-=np.array(2*binom.cdf(cut,d,.5)>alpha,dtype=int)
    alt=binom.cdf(cut,d,loss/(win+loss))
    def probability(n):
        return float(binom.pmf(d[:n+1],n,win+loss) @ alt[:n+1])
    n80=next(n for n in range(1,stop+1)if probability(n)>=.80)
    return dict(gain=win,harm=loss,alpha=alpha,power_n19=probability(19),power_n24=probability(24),
        smallest_n_at_80pct=n80,power_at_n=probability(n80),power_prev=probability(n80-1))
def report():
    out=dict(coverage=coverage(),assumptions=[sizes(win,loss)for win,loss in [(.10,.05),(.15,.05),(.20,.05),(.15,.10),(.20,.10)]])
    for item in out['assumptions']:print(item['gain'],item['harm'],round(item['power_n19'],3),item['smallest_n_at_80pct'])
    assert out['coverage']['update']['full+fresh+repeat+reminder']['additional']==['qst_0415']
    save('analysis/design_limits.json',out)
if __name__=='__main__':report()
