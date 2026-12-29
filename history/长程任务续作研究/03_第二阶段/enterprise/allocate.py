"""Allocate an ingestion replay. No dates are invented. Evidentiary roles as defined before predictions."""
import hashlib,re,json,random,sqlite3
from pair_check import refs,D
from fetch import checksum
from collections import Counter
from pathlib import Path
INDEX=D/'assets/office.sqlite'
# article marked by the benchmark's conclusion. Index 0/1 by external ID, then raw size and name.
# Includes topic-specific additions where the second source is a clarification rather than a reversal.
UPDATE={411:(1,59),412:(1,152),414:(0,10),415:(0,57),416:(0,115),417:(0,38),418:(1,58),419:(0,56),
 420:(1,84),421:(0,10),422:(0,50),423:(0,13),424:(0,47),425:(0,55),426:(0,77),427:(1,53),428:(0,97),429:(0,25),430:(1,87)}
# First handover in the process tasks starts from the operational document most directly responsible for the work.
PRIMARY={431:'Emergency rollback: Serving Runtime',433:'Production secret rotation runbook',440:'SOP: intake and coordination',
 441:'Private Deployments: Upgrade Go/No-',442:'Production Change Management Standa',444:'Hosted API model intake: third-part',
 445:'Design Spec: Model Version Rollouts',447:'Serving Runtime Hotfix Runbook'}
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,x):
 p=Path(p);p.parent.mkdir(exist_ok=True,parents=True)
 if p.exists():assert read(p)==x,p
 else:p.write_text(json.dumps(x,ensure_ascii=False,indent=1)+'\n')
def conn():
 c=sqlite3.connect(INDEX.as_uri()+'?mode=ro&immutable=1',uri=True)
 c.execute('pragma query_only=on')
 return c
def label(n):return 'F%06d'%n
def build():
 assert __debug__ and not (D/'runs').exists() and not (D/'experiment.lock.json').exists()
 c=conn();qrefs=read(D/'assets/references.json')
 assert checksum(INDEX)==read(D/'index.json')['sha256']
 by=refs()
 assert set(by)==set(UPDATE)|{413}
 assert {int(r['ref']['question_id'][-3:])for r in qrefs.values()if r['ref']['question_type']=='completeness' and len(r['ref']['answer_facts'])>=10}==set(PRIMARY)
 # First validate the disputed row; never use it to grade the agent.
 old,updated=by[413]['docs'];assert old['doc']==updated['doc'] and old['text']!=updated['text']
 assert '5 business day'in updated['text'] and '72h'in by[413]['q']['gold_answer']
 selected={};facts={};allids=[]
 for number in list(UPDATE)+list(PRIMARY):
    case='qst_%04d'%number;item=qrefs[case];r=item['ref']
    assert len(item['details'])==len(set(r['expected_doc_ids']))==len(r['expected_doc_ids'])
    collection={}
    for v in item['details']:
        d=c.execute('select id,hash,name,raw,src from docs where external_id=?',(v['doc'],)).fetchall()
        assert len(d)==1
        n,h,t,raw,src=d[0]
        assert h==sha(v['doc']+':'+sha(v['text'])) and raw==v['text'].replace(chr(0),' ') and t==v['title']
        collection[n]={'title':t,'doc_id':v['doc'],'hash':h,'source':src,'size':len(raw)}
    anchor=''
    if number in UPDATE:
        index,pos=UPDATE[number];d=by[number]['docs'][index]
        anchor=re.split(r'\n|\\n',d['text'])[pos-1]
        assert len(anchor.strip())>=8
        other={i for i,v in collection.items()if v['doc_id']!=d['doc']};assert len(other)==1;first=other.pop()
        role='update'
    else:
        first,=[i for i,r0 in collection.items()if r0['title'].lower().startswith(PRIMARY[number].lower())]
        role='process'
    extra=sorted(set(collection)-{first});assert extra
    allids+=list(collection)
    selected[case]=dict(case=case,initial=first,packet=extra,question=r['question'])
    facts[case]=dict(family=role,official_answer=r['gold_answer'],rubric=r['answer_facts'],docs={label(i):v for i,v in collection.items()},anchor=anchor)
 assert len(set(allids))==len(allids)==86
 # Independent deterministic background permutation across all rows, no target may appear by chance in an earlier batch.
 reserved=set(allids)
 from heapq import nsmallest
 order=nsmallest(5120,(i for i in range(1,511963)if i not in reserved),key=lambda i:sha('project-s2-unseen-20261218-'+str(i)))
 for code,t in selected.items():
    prior={t['initial'],*order[:511]};packed=prior|set(t['packet'])
    small={t['initial'],*t['packet'],*order[:5119-len(t['packet'])]}
    assert len(prior)==512 and len(small)==5120 and packed<=small and not set(t['packet'])&prior
 save(D/'allocation.json',dict(tasks=selected,background=order))
 save(D/'assessment/key.json',facts)
 print(len(selected),len(reserved),Counter(f['family']for f in facts.values()))
 print('Total key facts',sum(len(f['rubric'])for f in facts.values()),'ordinary + packet max',max(sum(v['size']for v in x['docs'].values())for x in facts.values()))
if __name__=='__main__':build()
