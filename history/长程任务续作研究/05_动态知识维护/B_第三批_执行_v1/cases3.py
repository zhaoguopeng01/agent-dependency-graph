"""Archive operations used for ruling. Output reflects observed work orders. No training."""
from examine3 import *
def refs(s,ref,path):
    k=s.rev(ref)
    return s.text[s.files[k][path]].splitlines()
def snippets(t,r,m,idx):
    lines=paper(t,r,m).splitlines()
    return {str(i):lines[i-1]for i in idx}
def seen(tag,role,m,needle):
    base=RUN/tag/role/m
    return [k.parent.name for k in sorted(base.glob("step*/request.json")) if needle in read(k)['messages'][0]['content']]
def early():
    s=Shelf('T1')
    lg='records/011325_Fp8LmHead/00000000-0000-0000-0000-000000000000.txt'
    log=refs(s,'@',lg)
    code=log[:611]
    same={v:code==refs(s,v,"train_gpt.py") for v in ['219d93d','3a72515','5b1311d','@']}
    need(list(same.values())==[True,True,False,False],same)
    op='diff e48427208f14 2d11a2c634b2 train_gpt.py'
    need(op in paper('T1','W','L'),op)
    message=list(s.operation(op))
    need('没有该版本' in message[0][-1],message)
    a=s.refs[11]
    need(a['commit'].startswith('2d11a2c634b2') and not a['available'],'availability')
    data=dict(utc=s.through,log=lg,recorded_environment=log[614],guide=refs(s,'@','README.md')[33],
              container=refs(s,'@','Dockerfile')[29],warning=s.commits[s.rev('219d93d')]['msg'],script_equals=same,
              old_version_issue=dict(h=snippets('T1','H','S',[9,21]),w=snippets('T1','W','S',[7,8,9]),
                no_history=snippets('T1','W','N',[7,13,16]),guard=snippets('T1','W','F',[8]),
                exact_log_seen={r+m:seen('T1',r,m,log[614])for r in 'HW' for m in ('FSLR' if r=='H' else 'FSLRN')}),
              unavailable_case=dict(ref=a,command=op,result=message,h=snippets('T1','H','L',[15,23]),w=snippets('T1','W','L',[11,20]),
                seen_flag=seen('T1','H','L','available":false,"commit":"2d11a2c634b2'),
                seen_sha=seen('T1','H','L','2d11a2c634b2'),last_fold=read(RUN/'T1/H/L/step005/visibility.json')['folded']))
    s.close()
    s=Shelf('T2')
    rows=[e for e in s.events if e.get('comment_id') in (2597509329,2597619256)]
    need(len(rows)==2,'integration')
    h=paper('T2','H','L')
    w=paper('T2','W','L')
    need('不再单独排移植' in h and '#71 已吸收' in w and op not in w,'replacement')
    data['next']=dict(utc=s.through,changes=rows,available_head=s.rev("PR71"),
       old_artifact_still_missing=list(s.operation(op)),h=snippets('T2','H','L',[17]),w=[v for v in w.splitlines() if '#71' in v],
       common_environment=snippets('T2','H','S',[13,26]),work=snippets('T2','W','S',[13]),
       optional_comparison=snippets('T2','W','R',[17]))
    s.close()
    return data
if __name__=='__main__':
    a=early()
    put(REPORT/'T1-T2-actions.json',a)
    print('Exact code and version checks:',a['script_equals'],a['unavailable_case']['seen_flag'],a['next']['available_head'][:10])
