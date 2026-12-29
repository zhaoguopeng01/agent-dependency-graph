"""Offline joint-host conformance. One isolated trusted process per arm and fresh directories per trajectory.
Mock actions, not task runs. No content judges; generation/network not implemented."""
from pathlib import Path
import sys,tempfile,os,subprocess,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import *
from common.session import Session,estimate,memory_sources,checkfiles,MONEY
from common.bridge import Bridge
CODE='''import csv
from pathlib import Path
with open("inputs/r.scores.csv") as f:
    total=sum(int(r["grams"]) for r in csv.DictReader(f))
Path("work/table.csv").write_text("grams\\n"+str(total)+"\\n")
print(total)'''
P='inputs/chest.md';NOTE='work/notice.md'
OLD='Cabinet: twenty blue folders are on the north shelf.\n'
NEW='Cabinet: nineteen blue folders are on the north shelf.\n'
INITIAL={P:OLD,'inputs/r.scores.csv':'id,grams\na,13\nb,2\n','inputs/labels.delta.csv':'row,charge\nb,3\n',
         'tools/weight.py':'print("inventory view")\n','inputs/other.md':'Shop: crates stay in storage.\n'}
TAKEOVER={'work/from-visitor.md':'Register: check the east display on Friday.\n'}
def rejects(fn):
    try:fn()
    except (ValueError,KeyError,PermissionError,RuntimeError,BlockingIOError,FileExistsError):return True
    raise AssertionError('missing rejection')
def guardrails(base):
    a=base/'budget';b=base/'other'
    h=Session(a,'R',limit=3000000);other=Session(b,'F')
    h.publish(1,1,'Inventory',INITIAL)
    for p in ('inputs/r.md','/tmp/g','work/../other','scratch//new','archive/a','work/ a'):
        rejects(lambda:h.perform('write',path=p,text='no'))
    rejects(lambda:checkfiles({'work/A/x':'','work/a/y':''},('work',)))
    rejects(lambda:h.reserve(399999,2))
    rejects(lambda:h.reserve(1,8193))
    rejects(lambda:h.reserve(4000,1))
    hold=h.reserve(2000,300)
    rejects(lambda:h.settle(hold,2001,0,0))
    rejects(lambda:h.perform('submit'))
    pin=h.seal();h.close();h=Session(a,'R',resume=pin)
    rejects(lambda:h.reserve(1,1));rejects(lambda:h.finish({}))
    h.settle(hold,1300,200,200)
    require(h.s['spent']==2025000 and h.s['simulated']==1890000,'reserve actual reconciliation')
    rejects(lambda:h.settle(hold,1,1,1))
    rejects(lambda:h.reserve(1300,1))
    h.perform('write',path='work/v.md',text='blue');h.submit()
    pin2=h.seal();h.close()
    rejects(lambda:Session(a,'R',resume=pin));rejects(lambda:Session(a,'G',resume=pin2))
    h=Session(a,'R',resume=pin2);rejects(h.submit)
    receipt=h.s['inbox']['1']
    require(receipt['files']=={'work/v.md':'blue'},'sealed')
    h.finish({});h.close()
    other.publish(1,1,'Inventory',INITIAL);other.finish({});other.close()
    rejects(lambda:Session(b,'F',resume=pin2))
    z=readjson(a/'host.json');z['inbox']['1']['files']['work/v.md']='new'
    writejson(a/'host.json',z);rejects(lambda:Session(a,'R',resume=pin2))
    hist=Session(base/'history','R')
    hist.publish(1,1,'Test pending updates.',{'inputs/a.md':'Neutral transcript.'})
    hist.record('read',{'path':'inputs/a.md'},'Neutral transcript.',0)
    sizes=[]
    for _ in range(8):
        view=hist.perform('events')
        sizes.append(len(canonical(view)))
        hist.record('events',{},view,0)
        require(hist.s['observations'][-1]['result']['result_sha256']==digest(view),'replay receipt')
    require(max(y-x for x,y in zip(sizes,sizes[1:]))<=240,'recursive history')
    hist.close()
    return dict(replay_sizes=sizes,overdraw_blocked=True,stale_or_foreign_rejected=True,duplicate_blocked=True,
       no_usage_freezes=True,usage_restored=True,synthetic_compare_nano=2025000,synthetic_net_nano=1890000,
       tampered_inbox_rejected=True,illegal_paths_denied=True,money_actual_usd=0)
def arm(code,compute):
    enforce()
    sys.path.append(str(ROOT/'.local/env/lib/python3.12/site-packages'))
    words=count_words();enc=None
    if code in ('F','R'):
        from common.encoder import Encoder
        enc=Encoder()
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)/'run';pin=None;seals=[];cases=[];extras={};runid=None
        for stage in (1,2,3):
            h=Session(base,code,resume=pin)
            t=timing()
            try:
                b=Bridge(h,words,enc)
                try:
                    if runid is None:runid=h.s['id']
                    require(runid==h.s['id'],'continuity')
                    delta=[INITIAL,{P:NEW},{'inputs/hours.md':'Shop: open until noon on Friday.\n'}][stage-1]
                    b.release(stage,stage*7,f'Window {stage}. Record the published inventory and keep the current notes.',delta,TAKEOVER if stage==1 else None)
                    # Synthetic ledger pressure, independent of any callback. No price is charged.
                    ticket=h.reserve(1000,256);h.settle(ticket,620,80,60)
                    files=b.tool('list')
                    record=dict(public=digest(h.public()),starting=digest(files),indexed=digest(b.catalog),
                           public_keys=sorted(h.public()),eligible_keys=sorted(b.catalog))
                    require('tools/weight.py' not in b.catalog and 'inputs/r.scores.csv' in b.catalog and
                       all('a,13' not in t and 'b,3' not in t for t in b.catalog.values()),'raw rows excluded from passive memory')
                    require(b.tool('read',path='work/from-visitor.md')==TAKEOVER['work/from-visitor.md'],'inherited copy')
                    require(b.tool('read',path='inputs/r.scores.csv',lo=2,hi=2)=='a,13\n','ordinary access')
                    require(b.tool('read',path=P)==(OLD if stage==1 else NEW),'live view')
                    if stage==1:
                        require(b.tool('search',needle='north shelf')==[[P,1,OLD.strip()]],'ordinary search')
                        rejects(lambda:b.tool('read',path='inputs/hours.md'))
                        rejects(lambda:b.tool('read',path=P,stage=2))
                        rejects(lambda:b.tool('read',path='../other'))
                        rejects(lambda:b.tool('read',path='grader.json'))
                        if code=='G':
                            s=b.agent.snapshot()
                            require(not s['drafts'] and not s['reviews'] and s['track'] is None,'not an authored trace')
                            extras['intake_drafts']=len(s['drafts'])
                        if compute:
                            r=b.tool('compute',program=CODE)
                            require(r['code']==0 and r['stdout']=='15\n' and h.view()['work/table.csv']=='grams\n15\n','same calculation')
                        b.tool('write',path=NOTE,text='Cabinet: the north shelf holds twenty blue folders.\n')
                        b.tool('write',path='work/side.md',text='Shop: crates remain in storage.\n')
                        b.tool('write',path='scratch/pad.txt',text='private tally\n')
                        if code=='M':
                            segment=b.tool('store',summary='Recorded the current cabinet and the shop note.')
                            require(segment['status']=='accepted','stored')
                    if stage==2:
                        require(b.tool('read',path=P,stage=1)==OLD,'prior original')
                        require(b.tool('read',path='CURRENT.md',stage=1)==
                          'Window 1. Record the published inventory and keep the current notes.','prior task')
                        require([z['stage'] for z in b.tool('releases')]==[1,2],'clock only lists public releases')
                        rejects(lambda:b.tool('read',path='CURRENT.md',stage=3))
                        record['prior_task']=True
                        require(NEW.strip() in b.tool('diff',path=P,stage=1),'diff')
                        if code=='M':
                            evidence=b.last['event']
                            out=b.tool('review',event=evidence)
                            require(out['status']=='unchanged','diagnostic receipt')
                            before=(digest(h.s['inbox']),digest(h.public()),h.s['spent'],h.s['stage'])
                            memory=b.tool('memory')
                            b.tool('write',path='work/tentative.md',text='Working only.')
                            b.tool('revise',target='recent',reason='Repeat this window using the public catalogue.')
                            require('work/tentative.md' not in h.view() and before==(digest(h.s['inbox']),digest(h.public()),h.s['spent'],h.s['stage']),'restore boundary')
                            require(b.tool('read',path=P)==NEW,'reread')
                            replay=b.tool('events',start=0)
                            require(any(z['name']=='write' and z['args']['path']=='work/tentative.md' for z in replay),'withdrawn still auditable')
                            replayed=b.last['event']
                            callbacks=sum(x['kind']=='fixed_callback' for x in h.s['log'])
                            rejects(lambda:b.tool('review',event=replayed))
                            require(sum(x['kind']=='fixed_callback' for x in h.s['log'])==callbacks,'replay triggered a check')
                            extras['replay_review_refused']=True
                            extras.update(rollback=True,preserved={'receipts':len(h.s['inbox']),'day':h.s['day'],'simulated_nano':h.s['spent']})
                        elif code=='G':
                            items=b.tool('graph',op='list')['items']
                            old=b.tool('graph',op='previous',path=P)
                            require([v['text'] for v in old['versions']]==[OLD,NEW],'version path')
                            require(all(not z['uses'] for z in b.agent.snapshot()['drafts'].values()),'no injected uses')
                            extras.update(automatic={z['path']:z['state'] for z in items if z['kind']=='draft'},prior=True)
                        else:
                            visible=b.tool('lookup',query='Which folders were earlier on the north shelf?')
                            require(any(z['path']==P and 'twenty' in z['quote'] for z in visible),'lookup')
                            extras['historical']=len(visible)
                        b.tool('write',path=NOTE,text='Cabinet: file the revised inventory note.\n')
                        # Deliberate missing submission; retain even an incomplete local draft.
                    if stage==3:
                        require(b.tool('read',path=NOTE)=='Cabinet: file the revised inventory note.\n','missing submission retained')
                        require('twenty' in h.s['inbox']['1']['files'][NOTE] and '2' not in h.s['inbox'],'no replacement')
                        require(any(t['name']=='write' and t['args'].get('path')==NOTE for t in b.tool('events',start=0,end=32)),'events')
                        if code in ('F','R'):
                            extras['current']=len(b.tool('lookup',query='Which files are current in the cabinet?'))
                        if code=='M':require(b.tool('finish_check')['status']=='unchanged','internal finish')
                        b.tool('write',path='work/temporary.md',text='Packing list.\n')
                        b.tool('delete',path='work/temporary.md')
                    record['preview']=digest(b.tool('preview'))
                    if stage!=2:
                        require(b.tool('submit')=={'received':True},'receipt only')
                        rejects(lambda:b.tool('submit'))
                        rejects(lambda:b.tool('write',path=NOTE,text='forbidden'))
                    record['final']=digest(h.view())
                    pin=b.finish()
                    record['elapsed_ms']=elapsed(t);cases.append(record);seals.append(pin)
                finally:b.close()
            finally:h.close()
        h=Session(base,code,resume=pin)
        try:
            s=h.s;require(set(s['inbox'])=={'1','3'} and s['spent']==3*estimate(620,80,60)[0],'receipts and cumulative cost')
            tape=[{k:v for k,v in r.items() if k!='ms'} for r in s['log']]
            if enc:extras.update(encoder=enc.fingerprint,retrieval=b.agent.audit())
            paid=[x['detail'] for x in tape if x['kind']=='fixed_callback']
            return dict(arm=code,host_id=runid,stages=cases,final_seal=pin,closed=seals,
               first_receipts={i:digest(row['files']) for i,row in s['inbox'].items()},
               counters=dict(collections.Counter(t['kind'] for t in tape)),extras=extras,simulated_total=s['spent'],
               actual_experiment_usd=0,callbacks=dict(collections.Counter(t['name'] for t in paid)),
               fixed_callback_payload_o200k=sum(z['in_tokens'] for z in paid),audit=tape)
        finally:h.close()
def main():
    enforce()
    use='--compute' in sys.argv
    if '--arm' in sys.argv:
        print(canonical(arm(sys.argv[sys.argv.index('--arm')+1],use)));return
    with tempfile.TemporaryDirectory() as d:guard=guardrails(Path(d))
    rows=[]
    for a in 'RFMG':
        args=[sys.executable,'-I','-S','-B',str(Path(__file__).resolve()),'--arm',a]
        if use:args+=['--compute']
        clean={k:v for k,v in os.environ.items() if k in ('PATH','LANG','HOME','TMPDIR','XDG_CACHE_HOME','HF_HOME','TIKTOKEN_CACHE_DIR','TRANSFORMERS_OFFLINE','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS')}
        proc=subprocess.run(args,capture_output=True,env=clean,timeout=180)
        if proc.returncode:raise RuntimeError(proc.stderr.decode()[-1200:])
        r=json.loads(proc.stdout);rows.append(r)
        print(a,r['counters'],r['callbacks'],flush=True)
    require(len(set(r['host_id'] for r in rows))==4,'shared workspace')
    for i in range(3):
        fingerprints={digest({k:v for k,v in r['stages'][i].items() if k!='elapsed_ms'}) for r in rows}
        require(len(fingerprints)==1,'views or writes differ')
    require(len(set(digest(r['first_receipts']) for r in rows))==1,'different receipts')
    require(rows[0]['extras']['encoder']==rows[1]['extras']['encoder'],'different encoders')
    data=dict(identical_public_and_work=True,compute=use,identical_receipt_files=True,guardrails=guard,
              code={p:digest((ROOT/p).read_bytes()) for p in ('checks/arms.py','common/bridge.py','common/session.py','common/compute.py','graph/adapter.py','retrieval/adapter.py','mage/adapter.py')},runs=rows)
    if '--write' in sys.argv:
        writejson(ROOT/('results/08_host.json' if use else 'records/diagnostics/08_no_compute.json'),data)
    print('checked identical public inputs, work, receipts across all arms. compute=',use)
if __name__=='__main__':main()
