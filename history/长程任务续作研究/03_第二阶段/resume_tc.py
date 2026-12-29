"""Continue only unissued requests, guarded by an exclusive lock and a single-use cursor.
The earlier 22-call bursts exited normally. Any unresolved request is a hard stop.
Do not mix this with standalone agent.py calls.
"""
from pathlib import Path
import fcntl, subprocess, os, json, sys, re
import agent
from agent import ROOT as D,load,check,Office,session,gpt_api,now,atomic
def pending():
 lk=check();tasks=load(D/'meta/tasks.json')
 first=None;total=0;out=D/'out'
 for f in out.rglob('request.json'):
    if not f.with_name('result.json').is_file():raise RuntimeError('unsettled '+str(f))
    total+=1
 if list(out.rglob('*.part')) or list(out.rglob('transport.json')):raise RuntimeError('transport in progress')
 for batch,ids in enumerate(lk['batches'],1):
    for code in ids:
        base=out/code
        for arm in ['v1','v2']+lk['order'][code]:
            folder=base/arm
            if first is not None and list(folder.glob('turn-*/request.json')):raise RuntimeError('out of order')
            if (folder/'final.json').is_file():continue
            if first is None:
                count=len(list(folder.glob('turn-*/result.json')))
                for i in range(1,1+count):
                    z=folder/f'turn-{i:03d}'
                    if not (z/'observation.txt').exists():raise RuntimeError('incomplete local result')
                    assert json.loads(load(z/'result.json')['choices'][0]['message']['content'])['ops']
                first=(batch,code,arm,count+1)
 return dict(issued=total,next=list(first) if first else [],cursor=('-'.join(map(str,(*first,total)))) if first else 'complete')
def assert_no_original_runner():
 proc=subprocess.run(['/usr/bin/pgrep','-f','(^|/|[[:space:]])[Aa]gent[.]py [0-9]+([[:space:]]|$)'],capture_output=True)
 if proc.returncode!=1 or proc.stdout.strip() or proc.stderr.strip():raise RuntimeError('previous process or process check inconclusive')
def resume(cursor,limit):
 if not 1<=limit<=22:raise ValueError(limit)
 directory=D/'dispatch';directory.mkdir(exist_ok=True)
 with (directory/'active.lock').open('a') as handle:
    fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert_no_original_runner()
    state=pending()
    if not state['next'] or state['cursor']!=cursor:raise RuntimeError('stale cursor')
    gpt_api.qualify()
    print('free lock, verified cursor',state,flush=True)
    data=load(D/'meta/tasks.json')
    batch=state['next'][0];budget=limit
    stamp=directory/(cursor+'.start.json')
    atomic(stamp,dict(utc=now(),pid=os.getpid(),state=state,limit=limit))
    while budget and state['next'] and state['next'][0]==batch:
        _,code,arm,next_number=state['next']
        base=D/'out'/code;dest=base/arm
        assert not (dest/'final.json').exists() and not (dest/f'turn-{next_number:03d}'/'request.json').exists()
        phase={'v1':0,'v2':1}.get(arm,2)
        inputs=[dict(brief=(base/ver/'brief.md').read_text(),queue=(base/ver/'queue.json').read_text()) for ver in ['v1','v2'][:phase]]
        desk=Office(data[code],phase,arm,inputs)
        extra=(D/'supplement'/f'{code}.txt').read_text() if arm=='evidence' else ''
        before=state['issued']
        new=session(dest,desk,extra,max_new=budget)
        state=pending()
        assert 0<new<=budget and state['issued']==before+new
        budget-=new
    atomic(directory/(cursor+'.end.json'),dict(utc=now(),state=state,new=limit-budget))
    print('settled',state,flush=True)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('must enable checks')
 if sys.argv[1:] == ['status']:print(json.dumps(pending()))
 elif len(sys.argv)==4 and sys.argv[1]=='continue':resume(sys.argv[2],int(sys.argv[3]))
 else:raise SystemExit('status or continue UNIQUE-CURSOR MAX-NEW')

