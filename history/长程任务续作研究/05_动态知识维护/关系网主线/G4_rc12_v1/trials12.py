"""Separated, explicit live extraction. Replaying never starts a model."""
from local12 import *
from subject11 import source,tr,DOCS
from dual12 import spec,decode
from concurrent.futures import ThreadPoolExecutor
import json
def plan():
    return dict(inputs={k:sha(tr.fmt(tr.bridge.request('G',*spec(source(k))))) for k in DOCS},
        client=read(P11/'old.lock.json')['client'],
        files={f:pin(HERE/f) for f in ['01_理论论证与验收约定.md','local12.py','trials12.py','dual12.py']},
        parent=pin(P11/'SHA256SUMS'))
def one(k,j,live=False,area='runs'):
    folder=HERE/area/k/str(j)
    if live:require(not folder.exists(),'already attempted')
    parts=source(k)
    raw,u=tr.isolated(*spec(parts),folder,not live)
    require(u['request_sha256']==read(HERE/'extract.lock.json')['inputs'][k] and u['events']==1 and u['stop']=='stop','isolation')
    edges,invalid=decode(parts,json.loads(raw))
    doc=dict(doc=k,round=j,edges=edges,invalid=invalid,usage=u)
    if live:write(folder/'checked.json',doc)
    require(doc==read(folder/'checked.json'),'drift')
    return doc
def run(cmd,area='runs'):
    lock=HERE/'extract.lock.json'
    if cmd=='freeze':write(lock,plan());return
    require(plan()==read(lock) and tr.identity()==plan()['client'],'identity or code drift')
    jobs=[(k,j) for j in range(1,4) for k in DOCS]
    lo,hi=dict(pilot=(0,1),first=(1,3),repeat=(3,6),last=(6,9))[cmd]
    for k,j in jobs[:lo]:
        r=one(k,j,False,area);require(r['edges'] and not r['invalid'],'prior failed')
    tr.install()
    def call(pair):
        r=one(*pair,True,area);u=r['usage']
        print(pair,len(r['edges']),r['invalid'],u['input'],u['output'],flush=True)
    with ThreadPoolExecutor(2) as ex:list(ex.map(call,jobs[lo:hi]))
if __name__=='__main__':run(*sys.argv[1:])
