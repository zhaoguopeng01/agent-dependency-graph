"""C3, a separate pilot using the verified one-user-message, no-tool protocol.
Never resume a legacy CLI thread or convert a previous answer into a new observation.
"""
from runner import *
import re,sys
from pathlib import Path
sys.path.insert(0,str(DIR.parent/'02_模型接口'))
from gpt_api import LocalAPI,payload,qualify
from isolated_client import DEFAULT_MODEL,ROOT as APIROOT
TARGET=DIR/'isolated_gpt'
EFFORT='medium'
def setup():
    verify();qualify()
    assert not TARGET.exists()
    assert read(APIROOT/'.audit/http_qualification.json')['passed']
    files=[DIR/'iso_agent.py',DIR/'runner.py',DIR/'experiment.lock.json',DIR/'analysis.py',
           APIROOT/'isolated_client.py',APIROOT/'gpt_api.py',APIROOT/'.audit/transport.json',APIROOT/'.audit/http_qualification.json']
    blocks=read(DIR/'gpt_agent/plan.json')['blocks']
    assert len({k for b in blocks for k in b})==48
    plan=dict(date=utc(),protocol='C3 isolated single-user-message actor, separately planned after S1 and C1, during C2. Same cases and order-0 prompts, no pooling or new primary test. One round only.',
         method='OpenAI Codex App Server with empty base and developer instructions, ephemeral thread and no tools. Logged in through ChatGPT. Server-side hidden conditions cannot be inspected.',
         endpoints='A5 versus E5 complete delivery over both checkpoints per source. F12 reads all new files. Exact paired test is exploratory, independent confirmation needs fresh sources.',
         blocks=blocks,model=DEFAULT_MODEL,effort=EFFORT,hashes={str(f.relative_to(DIR.parent)):hashfile(f) for f in files},
         budget='Recheck subscription each group. Stop opening groups at 34% displayed weekly use; never switch authentication or fall back to another model. No more than 192 successful calls. New responses only, except identical A5 and E5 requests within a checkpoint.')
    write(TARGET/'plan.json',plan);print(hashfile(TARGET/'plan.json'))
def plan():
    x=read(TARGET/'plan.json')
    if not all(hashfile(DIR.parent/p)==v for p,v in x['hashes'].items()):raise RuntimeError('C3 hash mismatch')
    return x
def obtain(api,req,where):
    body=payload(req['messages'][0]['content'],model=DEFAULT_MODEL,effort=EFFORT,schema=req['format'])
    if (where/'result.json').exists():
        if read(where/'request.json')!=body:raise RuntimeError('mismatch')
        got=read(where/'result.json')
    else:
        if (where/'request.json').exists():raise RuntimeError('inspect pending request')
        write(where/'request.json',body)
        got=api.post(body)
        write(where/'result.json',got)
    audit=got['audit']
    if not (audit['isolated_dynamic_tools'] and audit['per_call_ephemeral'] and audit['inherited_sources']==0 and
           audit['tools_requested']==0 and audit['authentication']=='chatgpt' and got['model']==DEFAULT_MODEL and
           audit['effort']==EFFORT and audit['developer_instructions']==audit['base_instructions']=='' and
           type(got['usage']['prompt_tokens'])==int): raise RuntimeError('C3 qualification failed')
    return decode({'message':got['choices'][0]['message']})
def run_iso(n):
    verify();x=plan();assert 1<=n<=8
    g=read(OUT/'gold.json')
    with LocalAPI() as api:
        for pos,k in enumerate(x['blocks'][n-1],1):
            d=TARGET/'run'/k
            q=obtain(api,select_request(k,0),d/'selector')
            h=ranked(k,0)[-1]
            a,valid=choose(q,h)
            sel={arm:z for arm,z in selections(a,h,g[k]['focus']).items() if arm in ('A5','E5','F12')}
            mapping={};reqs={}
            for arm,ids in sel.items():
                req=document_request(k,0,ids)
                label=hashlib.sha256(compact(req).encode()).hexdigest()[:18]
                reqs[label]=req;mapping[arm]=label
            for label in sorted(reqs,key=lambda z:stable('C3',k,z)):
                v=obtain(api,reqs[label],d/'calls'/label)
                for arm,f in mapping.items():
                    if f!=label:continue
                    for t in ('report','queue'):
                        if t in v:write(d/'files'/arm/(t+'.json'),v[t])
            write(d/'index.json',dict(sel=sel,valid=valid,mapping=mapping))
            print('C3',n,pos,k,len(reqs)+1,utc(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='enroll':setup()
    else:run_iso(int(sys.argv[1]))
