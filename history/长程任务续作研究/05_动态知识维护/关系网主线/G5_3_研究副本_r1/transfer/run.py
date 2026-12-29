"""Frozen diagnostic. No gold reads on predict. All comparisons consume identical inputs."""
from pathlib import Path
import sys,tempfile,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'second'))
from test import Ranked,HERE,GraphAdapter,canonical,require,write,verify,sha
from replay import V4,score
from common.util import enforce
enforce()
from common.session import Session
from common.encoder import dot
import subprocess
class Encoder:
    def __init__(self,rows):
        texts=sorted({s for v in rows for mapping in (v['sources'],v['drafts']) for s in mapping.values()})
        result=subprocess.run([str(V4/'.local/env/bin/python3'),'-I','-B',str(DIR/'encoder_worker.py')],
                           input=canonical(texts),text=True,check=True,capture_output=True)
        payload=json.loads(result.stdout)
        self.vectors=dict(zip(texts,payload['vectors'],strict=True))
        self.fingerprint=payload['fingerprint']
        self.stats=payload['stats']
    def encode(self,texts):return [self.vectors[t] for t in texts]


DIR=HERE/'transfer'
def observe(enc,v):
    with tempfile.TemporaryDirectory(dir=V4/'.local/tmp') as tmp:
        root=Path(tmp).resolve()
        session=Session(root/'neutral','G')
        g=Ranked(GraphAdapter(root/'adapter'))
        try:
            def pub(n,notes,task):
                session.publish(n,n,task,notes)
                g.start(n,session.public(),task)
            def act(op,**kwargs):
                output=session.perform(op,**kwargs)
                session.record(op,kwargs,output,0)
                return output
            old=v['sources']
            pub(1,old,'Prepare the working records.')
            for p in v['reads']:
                text=act('read',path=p)
                require(text==g.read(p),'receipt mismatch')
            for p,s in v['drafts'].items():
                act('write',path=p,text=s)
                g.write(p,s)
            # No change content or answers used for nearest neighbours.
            texts=sorted(set(old.values())|set(g.work.values()))
            E=dict(zip(texts,enc.encode(texts),strict=True))
            nearest={}
            for path,s in g.work.items():
                values={p:dot(E[s],E[t]) for p,t in old.items()}
                best=max(values.values())
                nearest[path]=[p for p,f in values.items() if f==best]
            state,seal=g.close_stage()
            binding=dict(graph=seal,nn=sha(canonical(nearest)))
            session.finish(binding);session.verify()
            g=Ranked.resume(root/'adapter',state,seal)
            require(sha(canonical(nearest))==binding['nn'],'lost neighbour')
            pub(2,v['changes'],'Review the new release and check current decisions.')
            observed=g.review()
            current=session.public()
            delta={p for p in current if current[p]!=old[p]}
            hits={p for p,nn in nearest.items() if delta.intersection(nn)}
            original=set(observed['native'])
            augmented=set(observed['union'])
            # All visible original files, no privileged state or reference answer.
            # Return text as well as pointers. Any unresolved source stays unapproved.
            documents={}
            before=len(g.records)
            for p in sorted({q for d in hits for q in nearest[d] if q in delta}):
                history=g.public_read(act,p,stage=1)
                revision=g.public_read(act,p)
                require(history==old[p] and revision==current[p],'old/new visibility')
                docs=dict(previous=history,current=revision,
                          old_pin=sha(history),new_pin=sha(revision),can_authorize=False)
                documents[p]=docs
            refs={d:[p for p in nearest[d] if p in documents] for d in hits}
            snap=g.g.snapshot()
            require(not snap['reviews'] and not any(i['uses'] for i in snap['drafts'].values()),'privilege')
            require(all(refs.values()),'missing text')
            g.g.end_stage()
            session.finish({});session.verify()
            return dict(observations={name:sorted(items) for name,items in {
                'native':original,'semantic':hits,'native_semantic':original|hits,
                'r2_complete':augmented,'r2_semantic':augmented|hits}.items()},
                nearest=nearest,retrieved=documents,refs=refs,
                source_bytes=sum(r['bytes'] for r in g.records[before:]),
                series=sha(canonical(v)),all=sorted(g.work),extra=sorted(hits-augmented))
        finally:g.g.close();session.close()

def evaluate(res,gold):
    require(res.keys()==gold.keys(),'missing case')
    stat={}
    for k,r in res.items():
        correct,safe,unknown=(set(gold[k][field]) for field in ('need','safe','uncertain'))
        require(set(r['all'])==correct|safe|unknown and len(r['all'])==len(correct)+len(safe)+len(unknown),'partition')
        for mode,rows in r['observations'].items():
            m=stat.setdefault(mode,dict(hit=0,miss=0,extra=0,uncertain=0,exact_known=0))
            marked=set(rows)
            m['hit']+=len(correct&marked);m['miss']+=len(correct-marked)
            m['extra']+=len(safe&marked);m['uncertain']+=len(unknown&marked)
            m['exact_known']+=int(marked-unknown==correct)
    return dict(metrics=stat,full_read_bytes=sum(r['source_bytes'] for r in res.values()),
                full_pairs=sum(len(r['retrieved']) for r in res.values()))
if __name__=='__main__':
    sub=HERE/'independent_c'
    verify(HERE/'evidence/program.sha256');verify(HERE/'second/second.sha256')
    verify(DIR/'lock.sha256')
    if sys.argv[1]=='predict':
        data=(sub/'stream.json').read_bytes()
        require(hashlib.sha256(data).hexdigest()==(DIR/'stream.sha256').read_text().split()[0],'data drift')
        enc=Encoder(json.loads(data))
        results={v['case']:observe(enc,v) for v in json.loads(data)}
        write(DIR/'pred.json',dict(rows=results,stats=enc.stats,encoder=enc.fingerprint))
    if sys.argv[1]=='judge':
        verify(DIR/'pred.sha256');verify(DIR/'stream.sha256')
        stats=evaluate(json.loads((DIR/'pred.json').read_bytes())['rows'],json.loads((sub/'gold.json').read_bytes()))
        print(canonical(stats))
        if not (DIR/'scores.json').exists():write(DIR/'scores.json',stats)
        else:require(stats==json.loads((DIR/'scores.json').read_bytes()),'score drift')
