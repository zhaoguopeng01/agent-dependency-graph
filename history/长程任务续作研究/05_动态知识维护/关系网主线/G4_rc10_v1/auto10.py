from audit10 import *
from refill10 import replenish
def measured():
    states=prepare()
    require(freeze(states)==read(ROOT/'frozen_views.json'),'frozen')
    out={}
    for t,s in states.items():
        pages=[json.loads(read(p/'try1/answer.json')['raw']['choices'][0]['message']['content'])['changes']
                    for p in sorted((PRE/f'sol/T{t}/calls').glob('*-extract'))]
        all_rows=sum(pages,[])
        old=compare(s,t)['summary']
        checks=[]
        for n,page in enumerate(pages,1):
            job=replenish(s,n,page,OPEN,peers=sum(pages[:n],[]))
            require(not job['over'] and not job['invalid'],str([i for i in job['items'] if i[-1]]))
            v=s.views[n-1]
            for c in page:
                pins,err=anchors(c['evidence'],s.z)
                for i,ns in pins.items():
                    shown=v['sources'].get(i,[])
                    require(shown is None or set(ns)<=set(shown)|set(job['missing'].get(i,[])),'missed line')
                    for a in set(ns)-set(shown or []) if shown is not None else []:
                        require(s.z.db[i]['body'].splitlines()[a-1] in job['text'],'physical proof')
                for k in [c['key'].strip()]+[k for group in c['requires'] for k in group]:
                    if k in s.rows:
                        require(fmt(s.rows[k]) in (v['text']+job['text']),'missing key')
                    if k!=c['key'].strip() and k in {r['key'].strip() for r in all_rows}:
                        require(k in job['peers'],'missing peer')
            checks.append({k:v for k,v in job.items() if k!='text'})
        actual=old['prepared']+sum(x['tokens'] for x in checks)
        resend=sum(tokens(read(folder/'try1/answer.json')['raw']['choices'][0]['message']['content']) for folder in sorted((PRE/f'sol/T{t}/calls').glob('*-extract')))
        out[t]=dict(resend=resend,plus_own=actual+resend,resend_save=round(100*(1-(actual+resend)/old['old']),2),old=old['old'],split=old['prepared'],combined=actual,
              reduction=round(100*(1-actual/old['old']),2),held=sum(len(x['pending']) for x in checks),
              pages=checks)
    return out
if __name__=='__main__':
    report=measured()
    for t,q in report.items():print(t,{k:v for k,v in q.items() if k!='pages'},[p['tokens'] for p in q['pages']])
    (ROOT/'refill_result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
