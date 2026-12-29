"""Only from locally frozen, allowlisted handover prompts. No automatic retry or old output replacement."""
import sys,fcntl,json,os
from pathlib import Path
from prepare import D,read,write,sha,now
import agent
from agent import arr,obj,strings,atomic,validate,check,power,gpt_api,MODEL,EFFORT
FILE=D/'revisions.lock.json'
ARMS=['live','recent','archive','reversed','highlight','background']
SCHEMA=obj({**strings('brief route action'),'numbers':arr({'type':'number'}),'source_ids':arr({'type':'string'})})
def loc(r,a):return D/'revision_out'/r/a
def payload(r,a):
 q=read(D/'cw_local'/'requests'/r/(a+'.json'))['text']
 return gpt_api.payload(q,model=MODEL,effort=EFFORT,schema=SCHEMA)
def verify():
 assert __debug__
 check()
 lk=read(FILE)
 for name,h in lk['files'].items():
    if sha(D/name)!=h:raise RuntimeError(name)
 count=0;pending=False
 for r,a in lk['schedule']:
    p=loc(r,a)
    if (p/'result.json').exists():
        assert not pending and payload(r,a)==read(p/'request.json')
        validate(read(p/'result.json'))
        assert (p/'brief.md').exists() and (p/'handover.json').exists();count+=1
    elif not p.exists():pending=True
    else:raise RuntimeError('unsettled '+str(p))
 return lk,count
def run(start,n):
 assert 1<=n<=12
 with (D/'dispatch/active.lock').open('a')as stream:
    fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
    from resume_tc import assert_no_original_runner
    assert_no_original_runner()
    lk,at=verify()
    if at!=start:raise RuntimeError('stale cursor')
    gpt_api.qualify()
    for r,a in lk['schedule'][start:start+n]:
        dest=loc(r,a);power()
        body=payload(r,a)
        assert not dest.exists()
        atomic(dest/'request.json',body)
        try:raw=gpt_api.complete(body)
        except Exception as e:
            atomic(dest/'transport.json',dict(utc=now(),error=type(e).__name__));raise
        atomic(dest/'result.json',raw);validate(raw)
        ans=json.loads(raw['choices'][0]['message']['content'])
        (dest/'brief.md').write_text(ans.pop('brief'))
        atomic(dest/'handover.json',ans)
        print('done',r,a,raw['usage']['prompt_tokens'],raw['usage']['completion_tokens'],now(),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='status':print(verify()[1])
 elif sys.argv[1]=='continue':run(int(sys.argv[2]),int(sys.argv[3]))

