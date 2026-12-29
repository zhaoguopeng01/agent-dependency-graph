"""Post-hoc audit of initial and later observations. A missed first page is not an incorrect answer."""
from prepare import D,read,write
from grade import ARMS
from recheck import savecsv
import statistics as st,collections
def run():
 dst=D/'analysis';rows=read(dst/'tc_items.json');gold=read(D/'judge/tc.json')
 items=[]
 for row in rows:
    code=row['id'];arm=row['arm']
    folder=D/'out'/code/arm
    v=read(folder/'final.json')
    g=gold[code][dict(v1=0,v2=1).get(arm,2)]
    h=g['doc'];line=g['anchor']
    obs=[[(d,n)for d,n in t['seen']]for t in v['trace']]
    start=next((i for i,a in enumerate(obs,1)if a),None)
    def hit(criteria):
        return next((i for i,a in enumerate(obs,1)if any(criteria(d,n)for d,n in a)),None)
    document=hit(lambda d,n:d==h)
    opening=hit(lambda d,n:d==h and g['opening']==n)
    section=hit(lambda d,n:d==h and g['opening']<n<=g['closing'])
    evidence=hit(lambda d,n:d==h and n==line)
    broad=any(z.lower().startswith(('read *','open *'))for t in v['trace']for z in t['ops'])
    if arm!='evidence':
        assert row['no_anchor']==int(evidence is None) and row['no_section']==int(section is None)
    items.append(dict(id=code,arm=arm,attached=int(v['attached']),first_source=start,
       target_file=document,target_title=opening,target_section=section,anchor=evidence,inspected_all_command=int(broad),
       later_anchor=int(start is not None and evidence is not None and evidence>start),
       later_section=int(start is not None and section is not None and section>start),
       first_anchor=int(start is not None and start==evidence),first_section=int(start is not None and start==section),
       after_anchor=(len(obs)-evidence if evidence else None),final_ok=row['ok'],latest_ok=row['latest']))
 savecsv(dst/'steps.csv',items)
 out={}
 for arm in ARMS:
    part=[i for i in items if i['arm']==arm]
    sums={f:sum(r[f]for r in part)for f in ['later_anchor','later_section','first_anchor','first_section','inspected_all_command']}
    out[arm]=dict(n=len(part),**sums,anchor_missing=sum(x['anchor']is None for x in part),section_missing=sum(x['target_section']is None for x in part),
        later_full_success=[x['id']for x in part if x['later_anchor'] and x['final_ok']],
        later_section_success=[x['id']for x in part if x['later_section'] and x['final_ok']],
        after_anchor_research=sum(bool(x['after_anchor'])for x in part),no_search=sum(x['first_source'] is None for x in part))
 write(dst/'steps.json',out)
 print('full',out['full'],'repeat',out['repeat'])
if __name__=='__main__':run()
