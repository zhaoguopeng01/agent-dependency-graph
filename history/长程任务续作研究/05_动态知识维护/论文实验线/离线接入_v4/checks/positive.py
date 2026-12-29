"""Joint access positive/negative controls omitted from the fixed common tape. No paid generation."""
from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import enforce,require,readjson,writejson,ROOT,digest,count_words
from common.session import Session
from common.bridge import Bridge
from checks.arms import rejects
from common.encoder import Encoder
from retrieval.adapter import RetrievalAdapter
def two():
    with tempfile.TemporaryDirectory() as d:
        pins=[];roots=[];prefixes=[]
        for label,a in [('one','R'),('two','R'),('three','M'),('four','G'),('five','F')]:
            h=Session(Path(d)/label,a)
            h.publish(1,1,'Prepare inventory.',{'inputs/f.md':'Cabinet: nine cases.'})
            h.perform('write',path='work/p.md',text='Nine cases.')
            h.submit();prefixes.append(digest(h.view()))
            pins.append(h.finish({'public':prefixes[-1]}));roots.append((h.root,a));h.close()
        require(len(set(prefixes))==1 and len(set(pins))==5,'prefix')
        rejects_n=0
        for i,(root,arm) in enumerate(roots):
            for j,seal in enumerate(pins):
                if i!=j:rejects(lambda:Session(root,arm,resume=seal));rejects_n+=1
                else:
                    h=Session(root,arm,resume=seal)
                    h.publish(2,2,'Another inventory.',{'inputs/h.md':'Stock check.'})
                    require(h.view()['work/p.md']=='Nine cases.' and h.s['inbox']['1']['files']=={'work/p.md':'Nine cases.'},'prefix receipt')
                    h.close()
        return dict(equal_prefix=True,own_loaded=5,foreign_denied=rejects_n,same_method_denied=2)
def positive():
    enc=Encoder()
    receipts=[]
    def reply(kind,p):
        # Explicit test double. Mandatory validation of the real gate before reaching the mock.
        receipts.append((kind,p.get('similarity')))
        if kind=='verify':return {'same_entity':True,'same_attribute':True,'conflict':True}
        if kind=='route':return {'intent':'historical' if len([k for k,x in receipts if k=='route'])==2 else 'current'}
        if kind=='halflife':return {'days':14}
        raise ValueError(kind)
    f=RetrievalAdapter('F',enc,reply,scope='positive')
    events=[dict(day=i,seq=i,path='inputs/dispatch.md',text='Depot: the loading dock accepts '+str(v)+' pallets per working shift.') for i,v in [(1,16),(2,17)]]
    for e in events:f.ingest([e])
    c=f.query('Which pallet limit applies at this depot?',2)
    old=f.query('Which dock capacity figures describe the depot?',2)
    require(len(c)==1 and c[0]['day']==2 and sorted(x['day'] for x in old)==[1,2] and f.audit()['calls']['route']==2,'positive activation')
    r=RetrievalAdapter('R',enc,None,scope='positive-r');r.ingest(events)
    require(len(r.query('Which pallet limit applies at this depot?',2))==2,'unfiltered')
    return dict(calls=receipts,audit=f.audit(),F_current=len(c),F_archived=len(old),R=2,semantic_judgment='fixed synthetic positive only')
def mage():
    with tempfile.TemporaryDirectory() as d:
        h=Session(Path(d)/'roll','M')
        b=Bridge(h,count_words())
        b.release(1,1,'Observe inventory.',{'inputs/work.md':'Inputs are available.'})
        # Real token counter above the threshold. The response to the generated summary request is a fixture.
        b.tool('write',path='work/segment.md',text='material '*8400)
        require(b.last['status']=='accepted','threshold path')
        active=b.tool('memory')['boundaries'];require(len(active)==1,'segment')
        b.tool('submit');pin=b.finish();b.close()
        h=Session(Path(d)/'roll','M',resume=pin);b=Bridge(h,count_words())
        b.release(2,3,'Read new dispatch.',{'inputs/msg.md':'Storage entry.'})
        t=h.reserve(300,80);h.settle(t,77,23,42)
        b.tool('read',path='inputs/msg.md')
        prev=(digest(h.s['inbox']),digest(h.public()),h.s['day'],h.s['spent'])
        b.tool('revise',target=active[0],reason='Examine the first work segment from its beginning.')
        require((digest(h.s['inbox']),digest(h.public()),h.s['day'],h.s['spent'])==prev and
             'work/segment.md' not in h.view() and 'work/segment.md' in h.s['inbox']['1']['files'],'immutable across windows')
        b.finish();b.close()
        names=[x['detail']['name'] for x in h.s['log'] if x['kind']=='fixed_callback']
        require(names==['compress','maintain'],'one trigger')
        return dict(automatic_callbacks=names,cross_window=True,preserved_inbox_and_usage_and_day_and_updates=True)
if __name__=='__main__':
    enforce()
    r=dict(binding=two(),routed=positive(),M=mage())
    print(r['binding'],r['routed']['calls'],r['M'])
    path=ROOT/'results/10_branch_tests.json'
    if '--write' in sys.argv:writejson(path,r)
    else:require(digest(readjson(path))==digest(r),'branch check changed')
