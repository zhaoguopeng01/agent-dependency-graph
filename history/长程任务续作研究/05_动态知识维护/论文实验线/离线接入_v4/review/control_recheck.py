"""Recheck the local interfaces on fresh neutral material with deterministic callbacks."""
from pathlib import Path
import hashlib,json,math,runpy,sys
if not (sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and __debug__):
    raise RuntimeError('Run with Python 3.12 -I -S -B')
BASE=Path(__file__).resolve().parents[1]
CURRENT=BASE/'retrieval/adapter.py'
PRIOR=BASE/'retrieval/history/v4_2/adapter.py.txt'
MF=BASE/'mage/adapter.py'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blocked(fn,*args):
    try: fn(*args)
    except ValueError: return True
    raise AssertionError('expected rejection')
class Fixture:
    def __init__(self,scores=None):
        self.scores=scores or {}
        self.seen=[]
    def chunks(self,t,size,overlap):
        assert '\n' not in t and (size,overlap)==(256,32)
        return [(t,1,1)]
    def encode(self,texts):
        xs=[self.scores.get(t,1) for t in texts]
        return [[x,math.sqrt(1-x*x)] for x in xs]
    def decide(self,k,r):
        self.seen.append((k,r))
        if k=='verify':
            for p in ['left','right']:
                assert set(r[p])=={'path','text','quote','day','seq','start','end'}
            return dict(same_entity=True,same_attribute=True,conflict=True)
        if k=='halflife':return {'days':3}
        if k=='deadline':return {'status':'uncertain','expires_day':None}
        if k=='entity':return {'entity':None}
        raise AssertionError(k)
def timeline(R):
    events=[];scores={}
    def emit(t,score,day=1):
        i=len(events)+1
        events.append(dict(day=day,seq=i,path=f'office/{i}.md',text=t))
        scores[t]=score
    for n in range(23):emit(f'Device-{n}: green valid through day 2',.999-.001*n)
    emit('Board: red valid through day 2',.72)
    emit('Lock: black valid through day 2',.73)
    emit('Board: blue',.74,2)
    emit('Board: gray',.75,2)
    emit('Lock: purple',.76,4)
    encoder=Fixture(scores)
    r=R('R',encoder,None);f=R('F',encoder,encoder.decide)
    for d in [1,2,4]:
        group=[a for a in reversed(events) if a['day']==d]
        for b in [r,f]:
            b.ingest(group)
        if d==2:assert f.audit()['states']=={'A':25,'S':2,'E':0,'R':0}
        if d==2:
            f.query('current',3)
            assert f.audit()['states']=={'A':1,'S':1,'E':24,'R':1}
    ordinary=r.query('now',4,k=66);live=f.query('now',4,k=66);past=f.query('previously',4,k=66)
    assert [x['seq'] for x in ordinary]==list(range(1,11))
    assert [x['seq'] for x in live]==[28,27] and [x['state'] for x in live]==['A','A']
    assert [x['seq'] for x in past]==[28,27,26,25,24] and [x['state'] for x in past]==['A','A','S','R','R']
    assert f.audit()['verified']==4 and f.audit()['states']=={'A':2,'S':1,'R':2,'E':23}
    assert not r.audit()['logical_calls']
    assert all(x['quote']==events[x['seq']-1]['text'] and x['start']==x['end']==1 for x in ordinary+live+past)
    return dict(ordinary=[x['seq']for x in ordinary],live=[x['seq']for x in live],past=[x['seq']for x in past],states=f.audit()['states'])
AMBIGUOUS=[
    'Gate: it is false that the gate is open until day 2.',
    'Permit: access might be valid through day 2.',
    '西门：通行证可能有效至第2天。',
    '饮水：禁止声称有效至第2天。',
    'Gate: waiver valid only for two days.',
    'West: seats close at the start of day 3.',
    '西门：窗口必须在第2天前关闭。',
    'Gate: closes on day 3.']
CLEAR=['Hall: open 有效至第2天','Permit: the permit is valid through day 2.','西门：有效至第2天。','Lock: gray valid through day 2']
def deadlines(R):
    rows=[]
    for t in AMBIGUOUS+CLEAR:
        q=Fixture();f=R('F',q,q.decide)
        f.ingest([dict(text=t,path='request',seq=1,day=1)])
        v=f.trace()['records'][0]
        rows.append(dict(text=t,expiry=v['expires_day'],calls=f.audit()['calls']['deadline'],
                         day2=len(f.query('now',2)),day30=len(f.query('now',30)),past=len(f.query('previously',30))))
    return rows
def withdrawn():
    M=runpy.run_path(str(MF))['MageAdapter']
    calls=[]
    def cb(k,p):
        assert 'checkpoint-' not in str(p)
        calls.append(k)
        if k=='maintain':return {'ok':True,'reason':'observed'}
        assert k=='review'
        if p['evidence']['event']=='e4':
            return {'target':p['eligible'][-1],'reason':'pending update'}
        assert 'withdrawn text' not in str(p)
        return {'target':None,'reason':'unchanged'}
    n=lambda x:30
    m=M(cb,n);m.advance(1,'First')
    for i in [1,2,3]:
        m.observe('read',{'path':f'shelf{i}'},'Same value',f'checkpoint-{i}')
        m.compress('Same summary')
    m.advance(2,'Second')
    src=m.observe('read',{'path':'work/w'},'withdrawn text','checkpoint-4')['event']
    assert m.review(src)['restore']=='checkpoint-3'
    m=M.load(json.loads(json.dumps(m.dump())),cb,n)
    assert blocked(m.confirm_restore,'checkpoint-4')
    m.confirm_restore('checkpoint-3')
    assert m.view()['historical_review_evidence'][0]['fresh_read_required'] is True
    assert not m.view()['review_evidence']
    for _ in range(5):assert blocked(m.review,src)
    assert calls==['maintain']*3+['review']
    fresh=m.observe('read',{'path':'work/w'},'Checked again','checkpoint-5')['event']
    assert m.review(fresh)['status']=='unchanged'
    assert blocked(m.review,'e2')
    m.advance(3,'Third')
    assert blocked(m.review,fresh)
    assert len(m.view()['historical_review_evidence'])==2
    assert all(x['fresh_read_required'] for x in m.view()['historical_review_evidence'])
    return dict(reused_after_reload_blocked=5,fresh=fresh,calls=calls,old_window_blocked=True)
def audit(path):
    R=runpy.run_path(str(path))['RetrievalAdapter']
    return dict(version=sha(path),timeline=timeline(R),deadlines=deadlines(R))
if __name__=='__main__':
    result=dict(adapter=audit(CURRENT),mage=withdrawn(),mage_hash=sha(MF))
    if PRIOR.exists():
        old=audit(PRIOR)
        assert old['version']=='c88fa7e3fb59def0668845a47947fab321ed129820642c0f03be87ee36019c62'
        assert old['timeline']==result['adapter']['timeline']
        if sha(CURRENT)!=sha(PRIOR):
            for x in result['adapter']['deadlines']:
                if x['text'] in CLEAR:assert (x['expiry'],x['calls'],x['day2'],x['day30'],x['past'])==(2,0,1,0,0)
                else:assert (x['expiry'],x['calls'],x['day2'],x['day30'],x['past'])==(None,1,1,1,1)
    print(json.dumps(result,ensure_ascii=False,indent=2))
