"""Continuation of the authorized pair03, two independent clients.
Separate closed or active ledgers. Never route grading data through the live path.
"""
import os,sys,traceback,re,json,fcntl
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from client import NativeReader,prior,sha,verify,get,write,R,H,js,check
fee=prior.fee; listed=prior.c.listed
P=prior.S/'pair03'; LIVE=R/'live'; OFF=R/'offline'
OLD3=P/'budget.jsonl'
AUTH=dict(pair='pair03',independent=True,remaining_at_approval={'A':20,'D':21},
          spent_at_approval_nanoUSD=73697550,ceiling_nanoUSD=3000000000,
          stop_after_any_submission=True,repair_before_submission_only=True,
          previous_A='5fa75c72a598bc2542455b4dc96c55788aef7c39bca9af7ca95904a4870b866c',
          previous_ledger='88072bc74539d260655fe14af70bbb38be5a98b80db464c821f834a9407820ec')
oldcap=prior.cap
def check_previous():
    assert get(R/'approved.json')==AUTH
    assert sha(OLD3)==AUTH['previous_ledger'] and sha(P/'A.json')==AUTH['previous_A']
    assert get(P/'A.json')['records']==[] and not (P/'D.json').exists()
    assert sha(prior.S/'prelive.sha256')=='ab79fb16ae48fbafa614c25f85229c024ce080433656c00b95d88d8ebcc9d2e5'
    prior.match(prior.S/'prelive.sha256')
    assert fee.tally(listed(OLD3))==dict(total=6075000,arms={'A':6075000,'D':0},unresolved=0,attempts=1)
    assert sha(prior.OLD)==prior.INITIAL
    assert sum(prior.EXPECTED.values())+6075000==AUTH['spent_at_approval_nanoUSD']
def accumulated(books):
    spent={'A':0,'D':0};counts={'A':0,'D':0};unknown=0
    assert len(set(books))==len(books)
    for book in books:
        assert book.resolve()==book and book.is_file() and not book.is_symlink()
        rows=listed(book);t=fee.tally(rows)
        for arm in spent:
            spent[arm]+=t['arms'][arm]
            counts[arm]+=sum(r['event']=='reserve' and r['arm']==arm for r in rows)
        unknown+=t['unresolved']
    return dict(spent=spent,counts=counts,unknown=unknown,
            total=sum(prior.EXPECTED.values())+sum(spent.values()))
def fence(a,s,upper):
    assert a in ('A','D') and type(upper) is int and upper>0
    check(s['unknown']==0,'unreconciled reservation')
    check(all(0<=s['counts'][k]<=21 for k in 'AD') and s['counts']['A']>=1 and s['counts'][a]<21,'pair03 request cap')
    check(s['total']==sum(prior.EXPECTED.values())+sum(s['spent'].values()),'cross-book total')
    for k in 'AD':
        amt=s['spent'][k]+(upper if k==a else 0)
        check(0<=amt<=prior.BALANCE and amt+prior.EXPECTED[k]<=fee.ARM,'arm budget')
    check(s['total']+upper<=fee.CAP,'all attempts budget')
def previous_eligible(r):
    # No resampling a submitted answer or a normal completion with no answer.
    return (bool(r.get('stopped')) and r.get('records')==[] and not r.get('action_log')
            and not r.get('submitted_all') and r.get('cleanup') is True
            and not any(x.get('tool')=='submit_revision' for x in r.get('dynamic',[])))
def closed(a):
    books=[]
    for d in sorted(LIVE.iterdir()):
        assert d.is_dir() and not d.is_symlink() and d.resolve()==d
        begin=get(d/'start.json');k=begin['arm'];assert k in ('A','D')
        raw=d/(k+'.json')
        if k==a:check(raw.is_file() and previous_eligible(get(raw)),'same arm already submitted, closed or unverified')
        book=d/'budget.jsonl'
        assert all(z['arm']==k for z in listed(book))
        books.append(book)
    return books
def cap_checked(a,i,ledger,b,previous):
    assert sha(OLD3)==AUTH['previous_ledger']
    assert all(sha(f)==pin for f,pin in previous.items())
    oldcap(a,i,ledger,b)
    check(all(row['arm']==a for row in listed(ledger)),'different arm')
    fence(a,accumulated([OLD3,*previous,ledger]),fee.amount(b))
def run(stage,directory,a,name):
    real=directory is not None
    assert a in ('A','D') and re.fullmatch('[a-zA-Z0-9]{2,28}',name)
    assert re.fullmatch(r'/private/tmp/g52build_[A-Za-z0-9]{8}',stage)
    check_previous()
    probe=prior.initial()
    if real:
        assert re.fullmatch(r'/private/tmp/g52key_[a-zA-Z0-9]{8}',str(directory))
        assert prior.permitted() and not (H/'SHA256SUMS').exists()
        prior.match(R/'prelive.sha256')
    previous={f:sha(f) for f in closed(a)} if real else {}
    now=accumulated([OLD3,*previous])
    fence(a,now,1)
    dst=(LIVE if real else OFF)/name
    dst.mkdir(mode=0o700)
    ledger=dst/'budget.jsonl';ledger.touch(mode=0o600,exist_ok=False)
    assert ledger.resolve()==ledger
    write(dst/'start.json',dict(arm=a,real=real,state=now,labels=[p.parent.name for p in previous],
        hashes=list(previous.values()),script=sha(Path(__file__)),client=sha(R/'client.py'),
        pins=sha(R/'prelive.sha256') if real else None))
    fee.LOG=ledger
    l=NativeReader(stage,a,label='real-recovery-r2' if real else 'native-bench-r2',debug=False)
    def cap(k,i,f,b):
        assert a==k and ledger==f
        cap_checked(k,i,f,b,previous)
    with patch.object(prior,'Client',NativeReader),patch.object(prior,'cap',cap):
        try:
            if real:prior.operate(l,'tag',prior.transport(directory,probe,ledger),paid=True)
            else:
                import fixture
                fixture.simulate(l,probe,ledger)
        except Exception as e:
            err=dict(name=type(e).__name__,stack=[[Path(f.filename).name,f.lineno] for f in traceback.extract_tb(e.__traceback__)])
            l.r['stopped']=err
            print('interrupted',a,err,flush=True)
            if not real:print('mock failure',str(e)[:280])
    l.r.setdefault('cleanup',hasattr(l,'b') and not l.b.top.exists())
    assert not any(s and s in js(l.r) for s in l.forbidden)
    write(dst/(a+'.json'),l.r)
    print('commits',len(l.r.get('records',[])), 'closed',l.r.get('submitted_all',False),
          'account' if real else 'fake meter',accumulated([OLD3,*previous,ledger]),flush=True)
    if l.r.get('stopped'):return 2
    rec=verify(get(dst/(a+'.json')))
    write(dst/'receipt.json',dict(arm=a,readers=rec,simulated=not real,source=sha(dst/(a+'.json')),ledger=sha(ledger)))
    return 0
if __name__=='__main__':
    if not __debug__ or not sys.flags.isolated or not sys.dont_write_bytecode:raise SystemExit(1)
    os.umask(0o077)
    mode,stage,*args=sys.argv[1:]
    if mode=='simulate':
        a,name=args
        raise SystemExit(run(stage,None,a,name))
    if mode!='real':raise SystemExit(1)
    d,a,name=args
    with (R/'approved.json').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        raise SystemExit(run(stage,Path(d),a,name))

