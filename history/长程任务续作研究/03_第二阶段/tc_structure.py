"""Post-hoc input diagnostics. Pure lexical lookups, never infer a final answer.
Only topic title, B and cutoff enter the query. No gold-dependent synonym list.
"""
from workspace import Office,source,load,squish,agenda_sections
from prepare import D,write
import re,math,csv,collections,statistics as st
def query(title):
 parts=[squish(x) for x in re.split(r'\(|\)|\s+/\s+|\s+and\s+|,',title)]
 return [x for x in parts if len(x)>=5]
def summarize():
 tasks=load(D/'meta/tasks.json');gold=load(D/'judge/tc.json')
 rows=[];save=D/'analysis';save.mkdir(exist_ok=True)
 for key,task in tasks.items():
    desk=Office(task,2,'full',[])
    ref=gold[key][-1];name=task['title'];needles=query(name)
    pid=(ref['doc'],ref['anchor'])
    heading=(ref['doc'],ref['opening'])
    command='decisions NEW '+'|'.join(needles)
    all_lines=list(desk.result_lines(command))
    all_seen={(i,j)for i,j,l in all_lines}
    titles=[(i,j)for i,j,l in all_lines if l.startswith('## ')]
    primary={(i,j) for i,j,l in desk.result_lines('decisions NEW '+name)}
    read=desk.request([command])
    first={(d,n)for z in desk.traces for d,n in z['seen']}
    docs=list(desk.period('NEW'))
    recent={v['month']for k,v in docs}
    decisions=list(desk.result_lines('decisions NEW *'))
    raw_coverage={(i,j)for i,j,l in decisions}
    sections=[(i,j) for i,j,l in decisions if l.startswith('## ')]
    same_doc_by_day=[(i,j)for i,j in sections if len(i.split('_'))>1]
    job_sources=sum(v['bytes']for d,v in docs)
    small=Office(task,2,'short',[]);order=Office(task,2,'repeat',[])
    assert dict(small.period('NEW'))==dict(docs)==dict(order.period('NEW'))
    assert all(k in desk.files for k in small.files)
    assert list(desk.files)==list(order.files)[::-1]
    before={v['month']for k,v in desk.files.items()if k not in small.files}
    body=source(desk.files[ref['doc']]['path'])
    extra=len((D/'supplement'/(key+'.txt')).read_text())
    rows.append(dict(id=key,meeting=ref['month'],title=name,full=len(desk.files),short=len(small.files),
        extra_months=len(before),extra_files=len(desk.files)-len(small.files),new_files=len(docs),new_bytes=job_sources,
        new_meetings=len(recent),new_topics=len(sections),available_bytes=desk.info()['document_bytes'],archived_fraction=1-job_sources/desk.info()['document_bytes'],
        main_title_end=int(pid in primary),parts_title=int(heading in titles),parts_end=int(pid in all_seen),parts_page1=int(pid in first),
        generic_end=int(pid in raw_coverage),matched_headings=len(titles),matched_docs=len({i for i,j in titles}),
        anchor_dist_from_end=ref['closing']-ref['anchor'],has_stage_word=int('stage'in body[ref['anchor']-1].casefold()),
        extra_chars=extra,first_page_chars=len(read),all_chars=sum(len(s) for s,z in desk.pages),request=command))
 with (save/'searchability.csv').open('w',encoding='utf-8-sig',newline='')as f:
    wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
 out=dict(n=len(rows),median={k:st.median(row[k] for row in rows) for k in ['full','short','extra_files','new_files','new_bytes','new_meetings','new_topics','available_bytes','archived_fraction','anchor_dist_from_end','matched_headings','extra_chars','all_chars']})
 for f in ['main_title_end','parts_title','parts_end','parts_page1','generic_end','has_stage_word']:
    out[f]=sum(row[f]for row in rows)
 out['no_end_from_parts']=[x['id']for x in rows if not x['parts_end']]
 out['same_as_latest_meeting']=sum(row['meeting']==tasks[row['id']]['checkpoints'][-1] for row in rows)
 out['final_meetings']=len({r['meeting']for r in rows})
 write(save/'searchability.json',out)
 print(out)
if __name__=='__main__':summarize()
