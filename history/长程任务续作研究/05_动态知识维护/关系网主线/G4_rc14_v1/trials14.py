"""Only explicit live invocation starts a client. Replay uses original receipts."""
import json
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from local14 import *
from subject11 import source,tr
from base6 import prior
from network13 import Network13
from network11 import candidate_receipt
from action14 import targets,static,validate,picked
EV=('9','13','wrong2','wrong3')
DOC=EV[:3]
ARMS=('direct','action')
def draft(ev):return 'wrong2' if ev=='wrong3' else ev
def inputs(ev):
    d=prior(int(ev) if ev.isdigit() else ev)[0]['input']
    return dict(instructions=d['共同委托'],now=d['当前时点'],task=d['当前任务'],
       sources=[dict(id=r['id'],text=r['text']) for r in d['截至当前的原件'] if r['id']!='H'],
       new=[k for k in d['本期新增'] if k!='H'])
@lru_cache(None)
def pool(k):
    parts=source(k);ix={p[0]:i for i,p in enumerate(parts,1)}
    extras=set();old=set()
    for j in (1,2,3):
        n=Network13();n.g.advance('01',[],{},{})
        edges=read(P11/f'runs/old/{k}/{j}/checked.json')['edges']
        active=n.extract(k,'01',parts,[candidate_receipt(parts,edges,'old')])
        locations=lambda edges:{(ix[e['src']],ix[e['dst']]) for e in edges}
        current=locations([e for e in active['edges'] if e['tier'] in ('priority','review')])
        extras.update(locations(read(P13/f'runs/{k}/{j}/checked.json')['edges'])-current)
        old.update(current)
    controls=sorted(old-extras,key=fp)[:4]
    return extras,{'e'+str(i):list(pair) for i,pair in enumerate(sorted(extras|set(controls),key=fp),1)}
def spec(lane,ev,arm):
    parts=source(draft(ev))
    if lane=='targets':return targets(parts,inputs(ev),arm)
    require(lane=='static','lane')
    return static(parts,pool(ev)[1],arm)
BATCHES=[('targets',('9',)),('targets',('wrong2','wrong3')),('targets',('13',)),('static',('9',)),('static',('wrong2','13'))]
def jobs(i):
    l,events=BATCHES[i]
    return [(l,ev,m) for ev in events for m in ARMS]
def root(l,e,a):return HERE14/'runs'/l/e/a
def key(*args):return '/'.join(args)
def plan():
    require(sum(len(pool(k)[0]) for k in DOC)==27,'different ungraded pool')
    return dict(client=read(P11/'old.lock.json')['client'],parent=pin(P13/'SHA256SUMS'),
       fixed={f:pin(HERE14/f) for f in ('local14.py','action14.py','trials14.py','01_调研论证与预设验收.md')},
       requests={key(*job):sha(tr.fmt(tr.bridge.request('G',*spec(*job)))) for i in range(5) for job in jobs(i)})
def one(job,live=False):
    d=root(*job)
    if live:require(not d.exists(),'previous attempt exists')
    msg,schema=spec(*job)
    raw,u=tr.isolated(msg,schema,d,not live)
    require(u['request_sha256']==read(HERE14/'trials.lock.json')['requests'][key(*job)] and
            u['events']==1 and u['stop']=='stop' and u['retries']==0,'isolation')
    out=json.loads(raw);validate(schema,out)
    ans=dict(output=out,usage=u)
    if live:write(d/'checked.json',ans)
    require(read(d/'checked.json')==ans,'receipt drift')
    return ans
def run(stage):
    f=HERE14/'trials.lock.json'
    if stage=='freeze':write(f,plan());return
    i=int(stage);require(0<=i<5 and plan()==read(f) and tr.identity()==read(f)['client'],'identity or request drift')
    for j in range(i):
        for job in jobs(j):one(job)
    tr.install()
    def call(job):
        a=one(job,True);u=a['usage']
        print(job,len(a['output']),u['input'],u['output'],flush=True)
    with ThreadPoolExecutor(max_workers=2) as workers:list(workers.map(call,jobs(i)))
if __name__=='__main__':run(sys.argv[1])
