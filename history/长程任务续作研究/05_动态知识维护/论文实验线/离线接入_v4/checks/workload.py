"""Offline volume calibration with real vectors, no scored documents or generative calls."""
import sys,math,tempfile,random,resource,time,os
from pathlib import Path
from collections import Counter,defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,digest,require,ROOT,timing,elapsed,count_words,canonical,writejson,readjson
from common.encoder import Encoder
from retrieval.adapter import RetrievalAdapter
SHAPES={'transfer':(26,168,10),'ongoing':(28,178,50)}
ENTITY_COUNTS=[42,12,3,1]
TEMPLATES=[
    'the lens cleaning team recorded {v} dry cycles on the field log.',
    'the north loading bay received {v} additional protective covers.',
    'air temperature stayed at {v} degrees during the manual inspection.',
    'the courier collected {v} sealed notebooks from the orange cabinet.',
    'the backup power cell lasted {v} hours on the equipment bench.',
    'the technician found {v} small fragments under the tripod base.',
    'the wind gauge registered {v} knots before routine maintenance.',
    'the regional team scheduled {v} workshop places for visiting staff.',
    'reserve {v} minutes for the focus adjustment and optical check.',
    'archive {v} photos of the roof fixtures for the facilities team.',
    'allow {v} minutes for the surface reflection survey at dusk.',
    'take {v} readings during the afternoon calibration of the light meter.']
def documents(shape,entities):
    n,lines,_=SHAPES[shape];rng=random.Random(937)
    roles=[i%entities for i in range(lines)]
    random.Random(81).shuffle(roles)
    body=[f'Station-{roles[i]+1:02}: '+rng.choice(TEMPLATES).format(v=i+10) for i in range(lines)]
    files=[];j=0
    for i in range(n):
        count=lines//n+(i<lines%n)
        files.append(dict(day=1+((i*8)//n),seq=1+i,path=f'field/entry-{i+1:02}.md',text='\n'.join(body[j:j+count])+'\n'))
        j+=count
    require(j==lines and len(set(body))==lines,'unique lines')
    return files
class Callback:
    fingerprint='offline-invariant-v1'
    def __init__(self,tokens):
        self.tokens=tokens;self.words=Counter();self.replies=Counter();self.calls=Counter();self.high=Counter()
    def __call__(self,kind,payload):
        val={'route':{'intent':'current'},'verify':{'same_entity':True,'same_attribute':False,'conflict':False},
            'halflife':{'days':14}}[kind]
        n=self.tokens(canonical(payload));self.calls[kind]+=1;self.words[kind]+=n
        self.high[kind]=max(self.high[kind],n);self.replies[kind]+=self.tokens(canonical(val))
        return val
def reference(path,events):
    # Independent dense-matrix check on the persisted index, grouping solely by public subject.
    import numpy as np
    archive=readjson(path)['state'];rows=archive['rows']
    texts=[s for e in events for s in e['text'].splitlines()]
    require([r['text'] for r in rows]==texts,'every line once')
    V=np.array([r['vector'] for r in rows],dtype=np.float64)
    subjects=np.array([s.split(':')[0].casefold() for s in texts])
    require((subjects==np.array([r['entity'] for r in rows])).all(),'public subjects')
    equal=subjects[:,None]==subjects[None,:]
    pair=np.triu(equal,1)
    require(np.isfinite(V).all(),'finite stored vectors')
    scores=np.einsum('ik,jk->ij',V,V,optimize=False)[pair]
    require(np.isfinite(scores).all() and abs(scores).max()<=1.00001,'finite cosine in range')
    require(np.max(abs((V*V).sum(axis=1)-1))<1e-5,'vector norm')
    return dict(pairs=len(scores),candidates=int((scores>0.7).sum()),distance_to_cut=float(np.min(abs(scores-0.7))),
        quantiles=dict(zip(('min','p25','p50','p75','max'),np.quantile(scores,[0,.25,.5,.75,1]).round(6).tolist())),
        subject_sizes=sorted(Counter(subjects.tolist()).values()))
def parity(enc,tokens):
    # Exactly one sentence per document => identical indexing units across methods under inert management.
    ev=[dict(e,text=e['text'].splitlines()[0]) for e in documents('transfer',12)]
    rows=[];answers=[]
    for mode in ('R','F'):
        a=RetrievalAdapter(mode,enc,Callback(tokens),scope=mode+'-parity')
        a.ingest(ev)
        q=[]
        for text in ('current optical adjustment','current courier arrivals','current lighting survey','earlier wind gauge results'):
            hits=a.query(text,8,k=40)
            q.append([(x['path'],x['start'],x['end'],x['quote'],x['score']) for x in hits])
        answers.append(q)
        rows.append(a.audit())
    require(answers[0]==answers[1] and all(len(q)==10 for q in answers[0]),'active/no decay equal units')
    return dict(same_units=True,detailed_top10_equal=True,queries=4,records_per_method=len(ev),top10_digest=digest(answers[0]),summary=rows)
def run(shape,n,mode,enc,tok):
    ev=documents(shape,n);dec=Callback(tok)
    scope=f'offline-{shape}-{n}-{mode}'
    a=RetrievalAdapter(mode,enc,dec,scope=scope)
    first=enc.stats.copy();t=timing();cpu=time.process_time()
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'index'
        boundaries=[];cold_count=0
        for i in range(1,9):
            a.ingest([e for e in ev if e['day']==i])
            r=a.audit()
            boundaries.append({k:r[k] for k in ('events','day','facts','candidates','comparisons','logical_calls')})
            if i==4:
                h=a.save(path)
                a=RetrievalAdapter.load(path,enc,dec,scope=scope,mode=mode,expected_digest=h)
                require(r==a.audit(),'restored')
                cold_count+=1
        build_ms=elapsed(t)
        hit_bytes=0;hitwords=0;lookup={e['path']:e for e in ev}
        for j in range(SHAPES[shape][2]):
            q=f'Equipment checks and roof work for report {j+1}, Station-{j%n+1:02}'
            hits=a.query(q,8)
            require(len(hits)==10,'recall cap')
            hitwords+=tok(canonical(hits))
            for h in hits:
                e=lookup[h['path']]
                require(e['text'][h['char_start']:h['char_end']]==h['quote'] and digest(e['text'])==h['sha256'],'provenance')
                require(1+e['text'].count('\n',0,h['char_start'])==h['start'] and
                    1+e['text'].count('\n',0,h['char_end']-1)==h['end'],'positions')
            hit_bytes+=len(canonical(hits).encode())
        a.save(path);size=path.stat().st_size
        measured=elapsed(t);cpu_ms=round(1e3*(time.process_time()-cpu),3)
        r=a.audit()
        require(not (r['pending'] or r['degraded'] or r['errors']),'no callback or indexing failure')
        require(r['logical_calls']==sum(dec.calls.values()) and hit_bytes==r['retrieved_bytes'],'all calls')
        if mode=='F':
            cross=reference(path,ev)
            require(r['comparisons']==cross['pairs'] and r['candidates']==cross['candidates']==r['verified']
                and n==r['entities'] and r['facts']==SHAPES[shape][1],'independent count')
            require(r['calls']['route']==SHAPES[shape][2] and r['calls']['halflife']==r['facts'],'no early routing')
        else:
            cross=None;require(r['logical_calls']==0 and r['facts']==len(ev),'R unfiltered')
        return dict(shape=shape,entities=n,method=mode,event_hash=digest(ev),files=len(ev),lines=sum(len(e['text'].splitlines()) for e in ev),
            raw_o200k=sum(tok(e['text']) for e in ev),audit=r,independent=cross,
            auxiliary_o200k=dict(in_payload=dict(dec.words),biggest_payload=dict(dec.high),fixed_reply=dict(dec.replies)),
            retrieved_o200k=hitwords,stages=boundaries,restores=cold_count,storage_bytes=size,
            hardware=dict(build_ms=build_ms,elapsed_ms=measured,cpu_ms=cpu_ms,process_maxrss_macos_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  encoding={k:round(v-first[k],4) for k,v in enc.stats.items()}))
def main():
    enforce()
    tok=count_words();enc=Encoder()
    result={'encoder_fingerprint':enc.fingerprint,'adapter':digest((ROOT/'retrieval/adapter.py').read_bytes()),'encoder':enc.meta,
        'parity':parity(enc,tok),'scope':'public-scale neutral field notes, not scored materials. Constant clock and negative conflict replies. No live semantic or billed calls.','runs':[]}
    print('equal top10',result['parity']['detailed_top10_equal'],flush=True)
    for s in SHAPES:
        for n in ENTITY_COUNTS:
            rows=[run(s,n,method,enc,tok) for method in ('R','F')]
            require(rows[0]['event_hash']==rows[1]['event_hash'],'same bytes')
            result['runs'].extend(rows)
            z=rows[1]
            print(s,n,z['raw_o200k'],z['audit']['comparisons'],z['audit']['candidates'],z['audit']['logical_calls'],z['hardware']['elapsed_ms'],flush=True)
    writejson(ROOT/'results/04_retrieval_scale.json',result)
if __name__=='__main__':main()
