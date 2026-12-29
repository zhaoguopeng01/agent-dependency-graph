"""Isolated inference, with verified cursors, immutable outputs and a global lock per batch.
The agent does not have a live interpreter, shell or database access.
"""
import sys,os,json,hashlib,fcntl,time,re,subprocess
from pathlib import Path
from office import Library,D,read,label
from fetch import checksum
sys.path.insert(0,str(D.parent))
import agent
from agent import gpt_api,MODEL,EFFORT,atomic,compact,validate,power,obj,arr,strings,now
LOCK=D/'experiment.lock.json'
ARMS=['initial','small','full','repeat','evidence','fresh']
FORM=obj({'ops':arr({'type':'string'}),**strings('memo action'),'sources':arr({'type':'string'})})
def path(k,a):return D/'runs'/k/a
def guard():
 if not __debug__:raise RuntimeError('assertions required')
 agent.check()
 lk=read(LOCK)
 for f,h in lk['files'].items():
    if checksum(D/f)!=h:raise RuntimeError('changed '+f)
 sig=(D/'assets/office.sqlite').stat()
 if [sig.st_size,sig.st_mtime_ns]!=lk['index_signature']:raise RuntimeError('index timestamp or size changed')
 return lk
def exclusive():
 gate=(D.parent/'dispatch/active.lock').open('a')
 fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
 from resume_tc import assert_no_original_runner
 assert_no_original_runner()
 return gate
def body(prompt,schema):
 return gpt_api.payload(prompt,model=MODEL,effort=EFFORT,schema=schema)
def record(p,prompt,schema,offline=False):
 req=body(prompt,schema)
 target=p/'result.json'
 if target.exists():
    assert req==read(p/'request.json')
    response=read(target)
 else:
    if offline:raise RuntimeError('missing result '+str(target))
    if p.exists():raise RuntimeError('unresolved technical state '+str(p))
    power();atomic(p/'request.json',req)
    try:response=gpt_api.complete(req)
    except Exception as e:
        atomic(p/'transport.json',dict(utc=now(),kind=type(e).__name__))
        raise
    atomic(target,response)
 validate(response)
 return response
def rendered(intro,log):
 acc='';folded=[]
 for j in reversed(range(len(log))):
    item=log[j]
    if acc and len(acc)+len(item)>138000:folded.append(j+1)
    else:acc=item+acc
 if folded:acc='Earlier tool results from turns '+str(sorted(folded))+' are folded. Any past page can be retrieved by number.\n'+acc
 return intro+('\nOperations and returns so far:\n'+acc if log else '')+'\nRequest the next operations or deliver the complete files.'
def text_outputs(a):
 return {'memo.md':a['memo'],'action.json':compact({'action':a['action'],'sources':a['sources']})}
def make_desk(k,arm):
 p=read(D/'allocation.json')
 prior=''
 if arm not in ('fresh','initial'):
    initial=path(k,'initial')
    prior='\n'.join((initial/f).read_text() for f in ('memo.md','action.json'))
 return Library(p['tasks'][k],arm,p['background'],prior)
def compute(k,arm,cap,offline=False):
 folder=path(k,arm)
 if not offline and(folder/'final.json').exists():raise RuntimeError('already delivered')
 office=make_desk(k,arm)
 intro=office.intro()
 log=[];i=0;usage={'input':0,'output':0,'cached':0};duration=0
 while True:
    dest=folder/('turn-%03d'%(len(log)+1))
    live=not (dest/'result.json').exists()
    if live and i>=cap:
        office.close()
        if offline:raise RuntimeError('partial call found')
        return i,None
    prompt=rendered(intro,log)
    response=record(dest,prompt,FORM,offline);i+=int(live)
    t=response['usage'];usage['input']+=t['prompt_tokens'];usage['output']+=t['completion_tokens']
    usage['cached']+=t['prompt_tokens_details']['cached_tokens']
    duration+=response['audit']['elapsed_seconds']
    a=json.loads(response['choices'][0]['message']['content'])
    if not a['ops']:
        outcome=dict(task=k,arm=arm,records=office.n,attached=[label(f)for f in office.attach],
           uses_history=bool(office.history),intro_sha=hashlib.sha256(intro.encode()).hexdigest(),turns=len(log)+1,
           **usage,seconds=round(duration,4),answer=a,trace=office.trace)
        office.close()
        for target,content in text_outputs(a).items():
            fp=folder/target
            if offline:assert fp.read_text()==content
            else:
                with fp.open('x')as f:f.write(content)
        if offline:assert read(folder/'final.json')==outcome
        else:
            atomic(folder/'final.json',outcome)
            print('closed',k,arm,len(log)+1,usage,round(duration,1),now(),flush=True)
        return i,outcome
    text=office.request(a['ops'])
    fp=dest/'observation.txt'
    if live:
        with fp.open('x')as stream:stream.write(text)
    else:assert fp.read_text()==text
    log.append('Commands '+compact(a['ops'])+'\n'+text+'\n')
def status(lk):
 issued=0;end=0;current=None
 for k,arm in lk['schedule']:
    f=path(k,arm)
    if not f.exists():pass
    elif current is not None:raise RuntimeError('unexpected order')
    complete=(f/'final.json').exists()
    turns=sorted(f.glob('turn-*'))
    for i,p in enumerate(turns,1):
        assert p.name==f'turn-{i:03d}'
        if not(p/'request.json').exists() or not(p/'result.json').exists():raise RuntimeError('unsettled '+str(p))
        if not (p/'observation.txt').exists()and not(complete and i==len(turns)):raise RuntimeError('interrupted local step '+str(p))
        issued+=1
    if complete:
        assert len(turns)==read(f/'final.json')['turns']
        end+=1
    elif current is None:current=(k,arm,len(turns)+1)
 return dict(issued=issued,complete=end,cursor='-'.join(map(str,(*current,issued))) if current else 'complete',case=None if not current else current[0])
def run(cursor,budget):
 assert 0<budget<=28
 with exclusive():
    lk=guard();p=status(lk)
    if p['cursor']!=cursor or cursor=='complete':raise RuntimeError('stale cursor')
    gpt_api.qualify()
    print('checked',p,flush=True)
    receipt=D/'dispatch'
    atomic(receipt/(cursor+'.start.json'),dict(utc=now(),pid=os.getpid(),state=p,budget=budget))
    before=p['issued'];current=p['case']
    while p['case']==current and budget:
        k,arm=lk['schedule'][p['complete']]
        count,closed=compute(k,arm,budget)
        assert count>0
        budget-=count
        if closed:
            _,review=compute(k,arm,0,True)
            assert closed==review
        p=status(lk)
        if closed and p['case']!=current:
            arms={a:read(path(k,a)/'final.json')for a in ARMS}
            assert arms['full']['intro_sha']==arms['repeat']['intro_sha']
            assert arms['full']['records']==arms['repeat']['records']==arms['evidence']['records']==arms['fresh']['records']==511962
            assert arms['small']['records']==5120 and arms['initial']['records']==512
            assert all(bool(r['uses_history'])==(a not in ('initial','fresh')) for a,r in arms.items())
            break
    atomic(receipt/(cursor+'.end.json'),dict(utc=now(),state=p,calls=p['issued']-before))
    print('settled',p,flush=True)
if __name__=='__main__':
 if sys.argv[1:] == ['status']:print(json.dumps(status(guard())))
 elif len(sys.argv)==4 and sys.argv[1]=='continue':run(sys.argv[2],int(sys.argv[3]))
 else:raise SystemExit('status or continue CURSOR BUDGET')
