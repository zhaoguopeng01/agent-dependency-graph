"""Post-hoc mechanism check on the reviewed failure. No tuning or resampling."""
from usage_trial12 import *
def single(m,j):
    require(m in ('pins','expand'),'bad arm')
    z,blocks=fixtures();k='hdo/宿主估计'
    row=next(r for r in sum(answers(2),[]) if r['key']==k)
    x,p=next((x,p) for x,p in blocks[j-1] if x['scope']==row['scope'])
    view=p if m=='pins' else augment(x['scope'],z.db,p)
    msg=GUIDE+'\n委托 '+z.words+'\n截止 '+z.epoch+'\n用途 '+fmt([x])+'\n原件\n'+z.render(view)
    form=spec('compact',j)[0][1]
    form['properties']['reviews'].update(minItems=1,maxItems=1)
    return (msg,form),view,x,z
def config():
    return dict(stage='post-hoc T2 singleton. 3 uses x original and expanded. Compare yes/no/unknown, explicit lines and cost.',
        files={f:pin(HERE/f) for f in ['single12.py','usage.lock.json']},
        requests={m+str(j):sha(tr.fmt(tr.bridge.request('G',*single(m,j)[0]))) for m in ('pins','expand') for j in range(1,4)})
def check(m,j,live=False):
    req,view,x,z=single(m,j)
    d=HERE/'single'/m/str(j)
    if live:require(not d.exists(),'already attempted')
    txt,u=tr.isolated(*req,d,not live)
    require(u['request_sha256']==read(HERE/'single.lock.json')['requests'][m+str(j)] and u['events']==1 and u['stop']=='stop','signature')
    a,=json.loads(txt)['reviews'];require(a['id']==x['id'],'wrong subject')
    a['invalid']=[[e['doc'],n] for e in a['evidence'] for n in e['lines'] if n not in view.get(e['doc'],())]
    out=dict(usage=u,output=a)
    if live:write(d/'checked.json',out)
    require(read(d/'checked.json')==out,'drift')
    return out
def execute(cmd):
    lock=HERE/'single.lock.json'
    if cmd=='freeze':write(lock,config());return
    require(read(lock)==config() and plan()==read(HERE/'usage.lock.json') and tr.identity()==plan()['client'],'freeze')
    tr.install()
    from concurrent.futures import ThreadPoolExecutor
    def launch(pair):
        r=check(*pair,True)
        print(pair,r['output']['verdict'],r['output']['invalid'],r['usage']['input'],r['usage']['output'],flush=True)
    jobs=[(m,j) for j in (1,2,3) for m in ('pins','expand')]
    if cmd=='pilot':jobs=jobs[:2]
    else:
        require(cmd=='rest','batch')
        for pair in jobs[:2]:require(not check(*pair)['output']['invalid'],'first pair')
        jobs=jobs[2:]
    with ThreadPoolExecutor(2) as pool:list(pool.map(launch,jobs))
if __name__=='__main__':execute(sys.argv[1])
