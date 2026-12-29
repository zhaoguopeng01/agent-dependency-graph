"""Descriptive sensitivity checks after two source ambiguities were discovered. Do not change primary values."""
from prepare import D,read,write
from grade import paired,evaluate,ARMS
import copy,statistics as st,math
def check():
 root=D/'analysis'
 raw=read(root/'tc_items.json')
 refs=read(D/'judge/tc.json');tasks=read(D/'meta/tasks.json')
 output={}
 ids=list(dict.fromkeys(x['id'] for x in raw))
 for label in ['strict','also_accept_conditional_T03','also_accept_alternative_T16','both_alternatives','exclude_T03']:
    groups={};cohort=[k for k in ids if k!='T03' or label!='exclude_T03']
    for case in cohort:
        for arm in ARMS:
            z={'v1':1,'v2':2}.get(arm,3)
            response=read(D/'out'/case/arm/'final.json')
            gold=refs[case][:z]
            ok=evaluate(response,gold,tasks[case])['ok']
            if case=='T03'and z>=2 and label in ['also_accept_conditional_T03','both_alternatives']:
                alt=copy.deepcopy(gold);alt[1].update(outcome='3?',action='CHECK')
                ok=max(ok,evaluate(response,alt,tasks[case])['ok'])
            if case=='T16'and label in ['also_accept_alternative_T16','both_alternatives']:
                alt=copy.deepcopy(gold);alt[0]['doc']='N202504_april-17'
                ok=max(ok,evaluate(response,alt,tasks[case])['ok'])
            groups[case,arm]=ok
    def array(a):return [groups[k,a]for k in cohort]
    p=paired(array('evidence'),array('full'))
    output[label]=dict(n=len(cohort),arms={a:sum(array(a))for a in ARMS},three_consecutive=sum(all(groups[k,a]for a in ['v1','v2','full']) for k in cohort),contrast=p)
 assert output['strict']['contrast']==read(root/'tc_summary.json')['evidence_vs_full']['ok']
 write(root/'robustness.json',output)
 print([(k,v['n'],v['arms']['full'],v['arms']['evidence'],v['three_consecutive'])for k,v in output.items()])
if __name__=='__main__':check()
