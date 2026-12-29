"""Offline replay of precisely the seven original examples, kept apart from the held-out set."""
import sys,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(R))
from g52 import G52
from workflow52 import review_plan,check_document
def pins():
    return {p:hashlib.sha256((R/p).read_bytes()).hexdigest() for p in (
      'workflow52.py','reach52.py','tests/test_coverage.py','g52.py','independent/nl_review_final.json')}
before=pins()
assert before['independent/nl_review_final.json']=='b4d3602a19624ac01114ddfdb0453fe006f3b83a2e7fc6f54574f5a0641488c0'
cases=json.loads((R/'independent/nl_review_final.json').read_bytes())['document_signals']
l=[]
for i,(q,t,old) in enumerate(cases,1):
    g=G52(scope='r1')
    g.publish('行政公文.md',1,t)
    r=review_plan(g,q)
    y=r['items'][0]
    issue=check_document(q,dict(state='review',evidence=[dict(path='行政公文.md',text=t)]))
    expected='requirement-without-issued-document' if i in (3,4) else None
    assert issue==expected and y['state']==('insufficient' if expected else 'review')
    assert not r['can_authorize'] and r['state']=='review' and len(r['outstanding'])>=1
    assert not g.x['reviews'] and not g._ephemeral
    assert y['positions'] and (not expected or expected in y['issues'])
    record=dict(i=i,request=q,text=t,old=old,new=issue,outcome=y['state'],read=y['meter']['characters'],returned=y['positions'],
                unresolved=len(r['outstanding']),authorizes=r['can_authorize'])
    l.append(record)
assert pins()==before
print(json.dumps(dict(pins=before,records=l,improved=[r['i'] for r in l if r['old']!=r['new']]),ensure_ascii=False,indent=1))
