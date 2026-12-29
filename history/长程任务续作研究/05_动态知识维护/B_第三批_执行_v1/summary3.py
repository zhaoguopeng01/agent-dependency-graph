"""Recompute project-level descriptive, paired and cost counts from sealed records."""
from decision3 import *
import itertools
def subtotal(tags):
    docs=[read(REPORT/t/'verdict.json') for t in tags]
    rows=[r for t in tags for r in read(REPORT/t/'cost.json')['rows']]
    costs=together(rows)
    method={}
    def total(kind,m,ds=docs,endpoint='pass_strict'):
        return sum(d['answers'][kind+m][endpoint]for d in ds)
    for m in ROLES+'N':
        hs=[r for r in rows if r['role']=='H' and r['method']==m]
        ws=[r for r in rows if r['role']=='W' and r['method']==m]
        sums=lambda xs:sum(r['total']for r in xs)
        cells=dict(W=total('W',m),wc=sums(ws),wn=sum(r['n_commands']==0 for r in ws),w_full=total('W',m,endpoint='content'),
                   w_over=sum(r['status']=='budget' for r in ws),total=sums(hs+ws))
        if hs:
            h=lambda i:docs[i]['answers']['H'+m]['pass_strict']
            w=lambda i:docs[i]['answers']['W'+m]['pass_strict']
            n=lambda i:docs[i]['answers']['WN']['pass_strict']
            avail=lambda i:hs[i]['status']=='done'
            bucket=lambda p:[t for i,t in enumerate(tags)if p(i)]
            cells.update(dict(H=total('H',m),hc=sums(hs),h_full=total('H',m,endpoint='content'),h_over=sum(r['status']=='budget' for r in hs),
                joint=len(bucket(lambda i:h(i) and w(i))),adv=bucket(lambda i:w(i) and not n(i)),loss=bucket(lambda i:not w(i) and n(i)),
                pass_vs_pass=bucket(lambda i:w(i) and n(i)),both_fail=bucket(lambda i:not w(i) and not n(i)),
                both_pass_available=bucket(lambda i:avail(i) and w(i) and n(i)),nohandoff_recovered=bucket(lambda i:not avail(i) and w(i)),
                available_handoffs=sum(avail(i) for i in range(len(tags))),H_pass_W_fail=bucket(lambda i:h(i) and not w(i)),
                H_fail_W_pass_with_text=bucket(lambda i:avail(i) and not h(i) and w(i))))
        method[m]=cells
    flags=lambda cond:sum(cond(d,m)for d in docs for m in ROLES)
    totals=dict(h=sum(d['totals']['h']for d in docs),w=sum(d['totals']['w']for d in docs),
        joint=sum(d['totals']['joint'] for d in docs),no_history=sum(d['totals']['no_history'] for d in docs),
        h_semantic=flags(lambda d,m:d['answers']['H'+m]['content']),w_semantic=flags(lambda d,m:d['answers']['W'+m]['content']),
        missing_h=flags(lambda d,m:d['answers']['H'+m]['status']!='done'),
        missing_w=flags(lambda d,m:d['answers']['W'+m]['status']!='done'),
        no_input_recovered=flags(lambda d,m:d['answers']['H'+m]['status']!='done' and d['answers']['W'+m]['pass_strict']),
        graded_passes_after_input=flags(lambda d,m:d['answers']['H'+m]['status']=='done' and d['answers']['W'+m]['pass_strict']),
        agree=sum(d['totals']['agree'] for d in docs),pairs=sum(d['totals']['pairs'] for d in docs))
    return dict(tags=tags,methods=method,totals=totals,costs=costs)
def aggregate(last):
    tags=[t for t in ORDER if t<=last]
    for tag in tags:
        clear=read(QC/(tag+'.accepted.json'))
        for f,h in clear['files'].items():need(digest(HERE/f)==h,f)
    allrows=[r for t in tags for r in read(REPORT/t/'cost.json')['rows']]
    h=read(REPORT/last/'harness.json')
    data=subtotal(tags)
    need(h['totals']['input']+h['totals']['output']==data['costs']['total'],'token discrepancy')
    pairs=[]
    for t in tags:
        met=read(REPORT/t/'verdict.json')
        rows={r['role']+r['method']:r for r in read(REPORT/t/'cost.json')['rows']}
        for m in ROLES:
            item={k:rows[name]for k,name in [('h','H'+m),('w','W'+m),('n','WN')]}
            valid=[met['answers'][x]['pass_strict'] for x in ('H'+m,'W'+m,'WN')]
            pairs.append(dict(tag=t,method=m,has_input=item['h']['status']=='done',passed=valid,
                  tokens=[r['total']for r in item.values()],executor_minus_cold=item['w']['total']-item['n']['total'],
                  workflow_minus_cold=item['w']['total']+item['h']['total']-item['n']['total'],
                  queries=[r['n_commands'] for r in item.values()],status=[r['status']for r in item.values()]))
    billing={}
    for k,base in [('first_screen',HERE/'ratings'),('double_blind',JUDGE)]:
        bills=[read(f) for t in tags for f in (base/t).rglob('usage.json')]
        billing[k]=dict(requests=len(bills),tokens=sum(u['input']+u['output'] for u in bills),wall=round(sum(u['wall']for u in bills),3))
    billing['client_tests']=sum(read(QC/'preflight.json')['usage'][u]+sum(i[u]for i in read(QC/'synthetic.json')['usage']) for u in ['input','output'])
    phases={label:together([r for r in allrows if func(r)]) for label,func in {
       'init':lambda r:r['role']=='H' and r['tag']=='T1','update':lambda r:r['role']=='H' and r['tag']!='T1',
       'execution':lambda r:r['role']=='W' and r['method']!='N','cold':lambda r:r['method']=='N'
    }.items() if any(func(r) for r in allrows)}
    data.update(harness=h['totals'],pairs=pairs,billing=billing,phases=phases,
        split=[subtotal(tags[i:i+2])for i in range(0,len(tags),2)],each=[subtotal([t]) for t in tags],
        period_io={t:dict(index_seconds=read(QC/(t+'.H.start.json'))['load'],archive=read(QC/(t+'.H.start.json'))['shelf'],
               raw_bytes=sum(f.stat().st_size for f in (RUN/t).rglob('*.json')))for t in tags})
    if len(tags)>1:data['after_initial']=subtotal(tags[1:])
    return data
def save(last):
    a=aggregate(last)
    dest=REPORT/('through_'+last+'.json')
    put(dest,a)
    print(last,a["totals"],a["costs"])
    for m,r in a["methods"].items():print(m,{k:r.get(k)for k in ('H','W','joint','hc','wc','total','adv','loss','wn','h_over')})
if __name__=='__main__':save(sys.argv[1])
