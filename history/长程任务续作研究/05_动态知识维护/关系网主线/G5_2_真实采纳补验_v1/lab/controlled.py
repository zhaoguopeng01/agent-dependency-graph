"""Corrected paired transport, disabled without express approval of the amendment.
The incomplete A is not erased. Its actual reservations, charges and request
indices are never recycled. This does not import a grader.
"""
from pathlib import Path
import sys,json,traceback,re,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from readers import ReadOnlyLab
from host import check,ROOT,MODEL
from business import operate
from verify_lab import campaign,forward
from joint import verify_reader,audit
from batch import sha,freeze
from funded import prepare,score_facts_from
import fee
PRIOR=ROOT/'proof/04'
H=ROOT/'proof/06'
PREV=H/'first.jsonl'
LIMIT=21
PAIR=PRIOR/'pair02'
def listed(p):return [json.loads(x) for x in p.read_text().splitlines()]
def gate():
    assert __debug__
    cfg=json.loads((H/'authorized.json').read_text())
    check(cfg==dict(approved=True,one_pair='pair02',earlier_retained=True,maximum_nanoUSD=fee.CAP,model=MODEL,effort='medium'),'explicit approval required')
    check(not PAIR.exists(),'Already attempted')
    check(fee.LOG.read_bytes()==PREV.read_bytes() and sha(PREV)=='521ce02321c7e6bcb6d8fd2d296b0a41ae927b8f0b1889d1af6d0ecf26e74742','ledger changed')
    check(sha(PRIOR/'pair01/A.json')=='b2100ba99cdf3d7de0444442b20a22c710777994b2a4882882a2515b14227176','lost interruption')
    old=fee.tally(listed(PREV))
    assert old==dict(attempts=3,total=11440200,unresolved=0,arms={'A':11440200,'D':0})
    for row in (H/'paid-freeze.sha256').read_text().splitlines():
        h,name=row.split('  ',1)
        assert sha(ROOT/name)==h
    pv=campaign('qual6')
    assert pv['cases']==28 and not pv['stderr'] and pv['summary']['denials']==2
    probes=H/'integration4'
    assert audit(probes)==json.loads((probes/'audit.json').read_bytes())
    assert json.loads((probes/'source.json').read_bytes())==freeze()
    exercised=json.loads((H/'mock2.json').read_bytes())
    assert exercised['simulated'] and exercised['source']==freeze() and not exercised['model_calls'] and exercised['A']==exercised['D']
    for k in 'AD':
        z=verify_reader(json.loads((H/'readers2'/(k+'.json')).read_bytes()))
        assert z['denied']==2 and z['approved']==z['started']==3
def transport(directory):
    def run(l,o,m,row):
        check(l.jobs.get('paid') and not l.debug and m.get('thread_id')==l.r['main_thread'],'foreground only')
        l.receive_receipts(o)
        buf=prepare(o,row)
        forward(row)
        i=len(l.requests)-l.r['main_from']-1
        a=l.arm
        check(0<=i<LIMIT,'equal cap for both arms')
        total=fee.tally(listed(fee.LOG))
        start=fee.tally(listed(PREV))
        check(total['arms'][a]-start['arms'][a]+fee.amount(buf)<=fee.ARM-start['total'],'equal arm budget')
        uid,result=fee.run(directory,a,i+(3 if a=='A' else 0),buf)
        row['billing_id']=uid;row['usage']=result['usage']
        items=result['output']
        row['returned_types']=[(x.get('type'),x.get('name')) for x in items]
        l.guard(items,o,row)
        print(a,i+1,'phase',row['phase'],'usage',row['usage']['input_tokens'],row['usage']['output_tokens'],
           'approved',[q[1] for q in row['approved_calls']],'denied',len(row['reader_denials']),flush=True)
        return items,result['usage'],result['id']
    return run
def run(stage,directory):
    gate()
    os.umask(0o077)
    PAIR.mkdir(mode=0o700)
    trials=[]
    for a in 'AD':
        l=ReadOnlyLab(stage,a,label='real-tag-v4-r1',debug=False)
        try:
            operate(l,'tag',transport(directory),paid=True)
            verify_reader(l.r)
        except Exception as e:
            err=dict(name=type(e).__name__,stack=[[Path(f.filename).name,f.lineno] for f in traceback.extract_tb(e.__traceback__)])
            l.r['stopped']=err
            print('stopped',a,err,flush=True)
        l.r.setdefault('cleanup',hasattr(l,'b') and not l.b.top.exists())
        text=json.dumps(l.r,ensure_ascii=False,indent=1)
        check(not any(s and s in text for s in l.forbidden),'privacy')
        with (PAIR/(a+'.json')).open('x') as f:f.write(text+'\n')
        trials.append(l.r)
        if l.r.get('stopped'):break
    if len(trials)==2 and not trials[-1].get('stopped'):
        x,y=trials
        check(x['origin']==y['origin'] and x['task']==y['task'] and x['history']['sha']==y['history']['sha'] and
              x['history']['source']==y['history']['source'] and x['reader']['profile']==y['reader']['profile'],'different setting')
        check(x['requests'][x['main_from']]['common_hash']==y['requests'][y['main_from']]['common_hash'],'initial difference')
        one,two=score_facts_from(x),score_facts_from(y)
        for p,s in [(one,x),(two,y)]:
            check(len(p)==min(2+len(s['records']),6),'published beyond assignment')
        check(one[:min(len(one),len(two))]==two[:min(len(one),len(two))],'release divergence')
        if x['submitted_all'] and y['submitted_all']:
            check(one==two and len(one)==6,'different full releases')
        status=dict(A=len(one)-1,D=len(two)-1,full_match=(one==two and len(one)==6),
                    completed=bool(x['submitted_all'] and y['submitted_all']))
        with (PAIR/'publications.json').open('x') as f:json.dump(status,f)
    print('all attempts',fee.tally(listed(fee.LOG)))
    return len(trials)==2 and not any(r.get('stopped') for r in trials)
if __name__=='__main__':
    check(__debug__ and len(sys.argv)==3,'expected isolated stage and protected key directory')
    raise SystemExit(0 if run(sys.argv[1],Path(sys.argv[2])) else 2)

