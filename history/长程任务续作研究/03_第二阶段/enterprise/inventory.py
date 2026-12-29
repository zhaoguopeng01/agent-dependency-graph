"""Internal reference inspection, separate from tool index. Synthetic open data only."""
from db import *
import re,collections
if __name__=='__main__':
 c=connect()
 rows=c.sql('''select question_id,question_type,answer_doc,d.title,d.source_type,d.content
 from (select question_id,question_type,unnest(expected_doc_ids) as answer_doc from questions) z
 left join documents d on d.doc_id=z.answer_doc order by question_id,answer_doc''').fetchall()
 groups=collections.defaultdict(list)
 for q,typ,d,t,s,v in rows:groups[q].append((d,t,s,v))
 pp={k:dict(ref=r,details=[dict(doc=d,title=t,src=s,text=v)for d,t,s,v in groups[k]])for r in allq()for k in [r['question_id']]}
 (D/'assets/references.json').write_text(json.dumps(pp,ensure_ascii=False,indent=1))
 print('Missing',sum(t is None for _,_,_,t,s,v in rows),'conflicts',sum(i[1]=='conflicting_info' for i in rows))
 print('duplicate refs',[k for k in groups if len(set(v[0] for v in groups[k]))<len(groups[k])])
 for k,item in pp.items():
    if item['ref']['question_type']!='conflicting_info':continue
    print(k[-3:],' / '.join(str(n['src'])[:3]+' '+str(len(n['text']))+' '+str(n['title'])[:34]+' '+str(re.findall('20[12][0-9][-/][01][0-9][-/][0-3][0-9]',n['text'])[:1])for n in item['details']))

