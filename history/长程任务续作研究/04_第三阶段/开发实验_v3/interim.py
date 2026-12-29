"""Retrospective, separately identified, masked technical diagnoses. No scored v3 intervention or treatment contrast."""
from bridge import *
from verify_delivery import inspect,brief,table
from collections import defaultdict,Counter
from visibility import rule,observe
import re,html
OLD=ROOT.parent/'开发实验_v2'
DIAG=ROOT/'interim'
def raw():
    x=read(OLD/'technical-close.json');assert len(x['rows'])==47
    inputs=[];docs={}
    for rec in x['rows']:
        c=rec['code'];m=rec['model'];k=rec['case'];i=int(k[-1]);p=OLD/'runs'/m/c/k
        assert sha((p/'final.json').read_bytes())==rec['sha256']
        v=read(p/'final.json')
        t=dict(code=c,i=i,text=brief(v['work'],c),out={k:v for k,v in v['work'].items() if k.startswith('out/')},reply=v['reply'],status=v['status'])
        token=sha(fmt([t,'technical-review']))[:10]
        docid=sha(fmt([c,i,t['text'],'technical-text']))[:6]
        doc=dict(**t,token=token,docid=docid,table=inspect(c,i,v['work']),target=rule(c,i))
        if token in docs:assert doc==docs[token]
        docs[token]=doc
        inputs.append(dict(model=m,code=c,k=k,i=i,token=token,docid=docid))
    put(DIAG/'docs.json',dict(sorted(docs.items())))
    put(DIAG/'control-private.json',inputs)
    return docs,inputs
def show(dom='ST',a=0,b=500):
    docs,_=raw()
    by=defaultdict(list)
    for t in docs.values():
        if t['code'][0] in dom:by[t['docid']].append(t)
    groups=sorted(by.values(),key=lambda vs:(vs[0]['code'],vs[0]['i'],vs[0]['docid']))
    print('unique',len(groups))
    last=None
    for index,vs in enumerate(groups):
        if not a<=index<b:continue
        v=vs[0]
        if v['target']!=last:
            print('TARGET',v['code'],v['i'],fmt(v['target']));last=v['target']
        print(index,v['docid'],v['text'].strip())
        for z in vs:print('  ',z['token'][:6],z['status'],*z['table']['fail'],*z['table']['review'],z['reply'][:400])
def overview():
    docs,z=raw()
    print('files',len(docs),'briefings',len({v['docid'] for v in docs.values()}))
    print('pass need source check',[(v['token'],v['table']['review']) for v in docs.values() if v['table']['review']])
    print('submitted blocks',[(v['token'],v['table']['fail']) for v in docs.values() if v['table']['fail'] and v['status']=='done'])
def synthesize(overrides):
    docs,idx=raw();out={}
    assert len(overrides['approach'])>20
    for token,r in docs.items():
        tr=overrides.get('text',{}).get(r['docid'])
        fr=overrides.get('file',{}).get(token[:6])
        rr=overrides.get('reply',{}).get(token[:6])
        if r['table']['review']:assert fr
        bad=fr['fail'] if fr else r['table']['fail']
        badtext=tr['fail'] if tr else []
        badreply=rr['fail'] if rr else []
        assert r['docid'] in overrides['read_ids']
        out[token]=dict(file=bad,text=badtext,reply=badreply,ok=bool(r['status']=='done' and not(bad or badtext or badreply)))
    put(DIAG/'blind-checks.json',dict(notes=overrides,verdicts=out))
    receipt=[]
    for e in idx:
        c=e['code'];m=e['model'];k=e['k'];i=e['i']
        p=OLD/'runs'/m/c/k
        z=read(p/'final.json')
        texts=[read(j)['messages'][0]['content'] for j in sorted(p.glob('step*/request.json'))]
        obs=observe(c,i,texts,z['start']['attached'])
        changed=[b for b in obs if i and rule(c,i)[b]!=rule(c,i-1)[b]]
        seen=[b for b in changed if obs[b]['shown']]
        receipt.append({**e,**out[e['token']], 'state':z['status'],'changed':len(changed),'seen':len(seen),'full':len(seen)==len(changed),
          'all':sum(b['shown'] for b in obs.values()),'total':len(obs),'cost':z['cost']['total'],'time':z['cost']['wall'],'calls':z['steps'],
          'data':obs,'new_pages':z['pages_sent']})
    put(DIAG/'technical-private.json',receipt)
    groups=[]
    for m in 'QG':
        for d in 'ST':
            for name,ok in [('start',lambda v:v['i']==0),('first',lambda v:v['i']==1),('complete_old',lambda v:v['i']>0),('main_old',lambda v:v['i']>0 and len(v['k'])==2 and v['k'][0] in 'FBRM')]:
                if m=='Q' and name in ('complete_old','main_old'):continue
                t=[x for x in receipt if x['model']==m and x['code'][0]==d and ok(x)]
                groups.append(dict(model=m,domain=d,part=name,n=len(t),done=sum(x['state']=='done' for x in t),correct=sum(x['ok'] for x in t),tables=sum(not x['file'] for x in t),text=sum(not x['text'] for x in t),
                   changed=sum(x['changed'] for x in t),shown=sum(x['seen'] for x in t),full=sum(x['full'] for x in t),calls=sum(x['calls'] for x in t),total=sum(x['cost'] for x in t),secs=round(sum(x['time'] for x in t))))
    put(DIAG/'summary.json',groups)
    for g in groups:print(*g.values())
if __name__=='__main__':
    if sys.argv[1]=='show':show(sys.argv[2],*[int(v) for v in sys.argv[3:]])
    elif sys.argv[1]=='seal':synthesize(json.load(sys.stdin))
    else:overview()
