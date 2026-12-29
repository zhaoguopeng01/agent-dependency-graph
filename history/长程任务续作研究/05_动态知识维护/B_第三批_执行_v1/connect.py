"""Live isolated Codex subscription preflight. Only a synthetic arithmetic request."""
from pathlib import Path
import sys,time,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"04_第三阶段/开发实验_v3"))
import bridge
from bridge import put,read,sha,fmt,utc
def need(ok,msg):
    if not ok: raise ValueError(msg)
def identity():
    ident=bridge.identity('G')
    prior=read(HERE.parent/"B_第二批_v1/protocol.lock.json")['settings']['client']
    need(ident==prior and ident['name']=='gpt-6.2-sol' and ident['effort']=='medium',ident)
    return ident
def record_context():
    core=bridge.gpt_api.core
    original=core.Rpc.get
    seen=[]
    def inspect(self):
        msg=original(self)
        if msg.get('method')=='thread/tokenUsage/updated':
            seen.append(msg.get('params',{}).get('tokenUsage',{}).get('modelContextWindow'))
        return msg
    core.Rpc.get=inspect
    return seen
def probe():
    path=HERE/'qc'/'preflight.json'
    need(not path.exists(),'already qualified')
    ident=identity()
    contexts=record_context()
    prompt='只把 137 加 26 的和填在 sum 中。'
    request=bridge.request('G',prompt,bridge.obj(sum={'type':'integer'}))
    t=time.monotonic()
    response=bridge.gpt_api.complete(request)
    text,usage=bridge.unwrap('G',response)
    need(json.loads(text)=={'sum':163},'synthetic calculation')
    data=dict(utc=utc(),identity=ident,request=request,audit=response['audit'],usage=usage,reply=text,
        seconds=round(time.monotonic()-t,4),context=contexts)
    put(path,data)
    print(data)
if __name__=="__main__":probe()
