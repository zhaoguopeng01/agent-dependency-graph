"""Versioned phase-2 scheduling only. Does not change any OS power setting or any frozen file.
On AC preserve original behavior. For supervised battery operation use a bounded
reserve and an explicit runtime estimate. All prediction and review functions
continue to run under the original lock, authorization, model and input guards.
"""
from pathlib import Path
import sys,subprocess,re,os
import run
from run import D,guard,now,atomic,read,checksum
import judge,nudge
ORIGINAL=run.power
LOG=D/'power_receipts'
def energy():
    txt=subprocess.run(['/usr/bin/pmset','-g','batt'],check=True,text=True,capture_output=True).stdout
    pct=re.search(r'(\d+)%',txt)
    if 'AC Power' in txt and 'Battery Power' not in txt:
        return dict(utc=now(),supply='AC',pct=int(pct[1])if pct else None)
    if 'Battery Power' not in txt or not pct:raise RuntimeError('No reliable power status')
    m=re.search(r'(\d+):(\d+)\s+remaining',txt)
    minutes=int(m[1])*60+int(m[2]) if m else 0
    if int(pct[1])<=35 or minutes<480:raise RuntimeError('Reserve reached, connect power')
    return dict(utc=now(),supply='battery',pct=int(pct[1]),minutes=minutes)
def safe():
    sample=energy()
    if sample['supply']=='AC' or sample['pct']>=40:ORIGINAL()
    return sample
def dispatch(mode,cursor,n):
    assert __debug__ and 0<n<=24 and mode in ['actor','review','reminder']
    assert checksum(run.LOCK)==nudge.PARENT and checksum(nudge.LOCK2)=='756c5acb0c02c172704bb5819e5203bc906c3c3f499e60e465a815d0c144796a'
    schedule=guard()
    if mode=='actor':
        assert run.status(schedule)['cursor']==cursor and cursor!='complete'
    elif mode=='review':
        assert judge.judge_status(schedule)==int(cursor)<324
    else:assert nudge.current()['cursor']==cursor
    first=safe()
    sub=LOG/(mode+'-'+cursor+'-'+str(os.getpid()))
    atomic(sub/'begin.json',dict(utc=now(),mode=mode,cursor=cursor,budget=n,first=first,version=checksum(Path(__file__))))
    samples=[]
    def before_request():
        sample=safe()
        samples.append(sample)
        atomic(sub/('power-%03d.json'%len(samples)),sample)
    # Dependency used exclusively at the pre-request power check in run.record.
    run.power=before_request
    try:
        if mode=='actor':run.run(cursor,n)
        elif mode=='review':judge.run_judges(int(cursor),n)
        else:nudge.dispatch(cursor,n)
    finally:
        run.power=ORIGINAL
        atomic(sub/'end.json',dict(utc=now(),checks=len(samples),last=samples[-1] if samples else first))
if __name__=='__main__':
    if sys.argv[1:]==['status']:print(safe())
    elif len(sys.argv)==4:dispatch(sys.argv[1],sys.argv[2],int(sys.argv[3]))
    else:raise SystemExit('status | actor/review/reminder CURSOR N')
