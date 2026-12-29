"""Two independent writing receipts, same prose at successive design revisions."""
import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import ROOT,G55,wire,require,SRC
from semantic55 import JOINT
AUD=ROOT/'audit'
def load(key):return json.loads((AUD/key).read_bytes())
def run(answers=None,review_pair=None):
    media=json.loads((SRC/'ops/evidence.json').read_bytes())['releases']
    requests={}; receipts=[];costs=[];results={}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        g=G55(root)
        try:
            draft='work/science.md'
            for n in (5,6,7):
                if n>5:g=G55.resume(root,seal)
                task=load('write5.json')['task']
                g.publish(n,media[n-1],task)
                if n>5:
                    plan=g.prepare_review('internal',since=n-1)
                    require(plan['complete'] and len(plan['packets'])==1,'incomplete')
                    requests[str(n)]=plan['packets'][0]
                    if review_pair:
                        first,basis=review_pair
                        from semantic55 import PROMPT,AXIS
                        def model(role,packet):
                            file='frozen_check.json' if role==PROMPT else 'frozen_second.json'
                            require(role in (PROMPT,AXIS) and packet==load(file)['cases'][str(n)],'authorship inputs')
                            return (first if role==PROMPT else basis)[str(n)]
                        results[str(n)]=g.assess('internal',model,since=n-1)
                    if answers:
                        before=g.read(draft)
                        def review(prompt,packet):
                            require(prompt==JOINT and packet==load('joint.json')['packets'][str(n)],'reviewer inputs')
                            return answers[str(n)]
                        result=g.review_with('internal',review,since=n-1)
                        require(not result['authorizations'] and before==g.read(draft),'advisory only')
                        results[str(n)]=result
                if n<7:
                    def author(request):
                        require(request==load(f'write{n}.json'),'writer input mismatch')
                        return load(f'author{n}.json')
                    costs.append(g.compose(draft,'internal',author))
                    rows=g.inspect(draft)['uses']
                    require(all(o['read'] and o['declared'] and not o['confirmed'] for r in rows for o in r['origins']),'read trace')
                    receipts.append(rows)
                    require(len(rows)==2 and len(rows[0]['origins'])==3 and len(rows[1]['origins'])==2,'source count')
                seal=g.end_stage();g.close()
        finally:g.close()
    require(costs[0]['text']==costs[1]['text'],'same value comparison')
    for i,n in enumerate((5,6)):
        for j,role in enumerate(('main','anchor')):
            row=receipts[i][j]; docs=media[n-1]
            texts=[(o['path'],docs[o['path']].splitlines()[o['first']-1]) for o in row['origins']]
            group=next(t.split(',')[1] for p,t in texts if p.endswith('design.csv') and t.startswith(role+','))
            require(group==('east' if (n==6 and j==0) else 'west'),'wrong cohort')
            require(any(t.startswith(group+',73,100,') and p.endswith('eval.csv') for p,t in texts),'metric mismatch')
            if j==0:require(any(t.startswith('release,78,') for p,t in texts),'threshold')
    return dict(prompt=JOINT,packets=requests),dict(writer=costs,records=receipts,judgments=results)
if __name__=='__main__':
    doc=AUD/'joint.json'
    if '--initial' in sys.argv:
        with doc.open('xb') as f:f.write(wire(run()[0]))
    else:
        packets,observed=run(load('joint_reply.json'))
        require(doc.read_bytes()==wire(packets),'mixed test review drift')
        q=observed['judgments']
        require(q['6']['queues']['basis_change']==['d1'] and not q['6']['queues']['change'],'same value reassignment')
        require(q['7']['queues']['change']==['d1'] and not q['7']['queues']['basis_change'],'decision flip')
        require(all(not r['queues']['basis_open'] for r in q.values()),'unresolved author test')
        print(json.dumps(observed,ensure_ascii=False,sort_keys=True,indent=1))
