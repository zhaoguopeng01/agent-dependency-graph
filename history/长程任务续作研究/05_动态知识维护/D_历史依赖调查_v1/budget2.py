"""Post-hoc size sensitivity. Uses the same rankings. No extra inference."""
from standards2 import *
import statistics
def estimate():
    seal1();X=db();a=json.loads((B2/'routes.json').read_bytes());support=json.loads((ROOT/'protocols/02.lock.json').read_bytes())['freeze']['allowed']
    rows=[]
    for m in ['B','Subject','Thread','Recent']:
        for n in [512,1024,2048,4096,8192,16384]:
            token=hits=0;miss=[];tally=0;current_only=0
            for k,w in a.items():
                if k=='M144388':continue
                baseline=w['methods']['C']['tokens'];limit=min(baseline+n,PACK)
                rr=w['methods'][m]
                if limit==PACK:s=rr['sent'];cost=rr['tokens']
                else:
                    chosen,cost,skip=pack(X[k],[X[i]for i in rr['order']],limit)
                    s=[x['id'] for x in chosen]
                assert cost<=limit
                token+=cost
                tally+=cost-baseline
                if k in support:
                    if set(s)&set(support[k]):hits+=1
                    else:miss.append(k)
                else:current_only+=cost-baseline
            rows.append(dict(method=m,extra_allowance=n,total=token,extra=tally,on_sufficient=current_only,hits=hits,missed=' '.join(miss)))
            print(m,n,hits,tally,flush=True)
    save_csv(B2/'posthoc_budget.csv',rows)
if __name__=='__main__':estimate()
