"""Offline only: independent readback of all successful calls, controls and gate."""
from collections import Counter
from network14 import Network14
from local14 import *
import trials14 as t
import audit_targets14 as scoring
from network11 import candidate_receipt
import json
def report():
    lock=read(HERE14/'trials.lock.json')
    require(lock==t.plan(),'lock')
    used=set();prior={read(x)['thread'] for d in (P13,P12,P11/'runs') for x in d.rglob('usage.json')}
    charges={};streams={a:{} for a in t.ARMS};details={};total=0;merged={}
    for i in range(5):
        for job in t.jobs(i):
            lane,ev,arm=job
            r=t.one(job);u=r['usage'];loc=t.root(*job)
            raw=read(loc/'try1/answer.json')['raw'];a=raw['audit']
            c=lock['client']
            require(raw['model']==c['name'] and a['effort']==c['effort'] and a['binary_sha256']==c['client']
              and a['per_call_ephemeral'] and a['authentication']=='chatgpt' and a['isolated_dynamic_tools'] and
              not any(a[x] for x in ('tools_requested','inherited_sources','developer_instructions','base_instructions'))
              and not u['retries'] and u['thread'] not in prior|used,'isolation')
            used.add(u['thread'])
            key=lane+'/'+arm;cost=charges.setdefault(key,Counter())
            cost.update({x:u[x] for x in ('input','output','reason','cached')})
            cost['total']+=u['input']+u['output'];total+=u['input']+u['output']
            if lane!='targets':continue
            k=t.draft(ev);parts=t.source(k)
            n=Network14();n.g.advance('01',[],{},{})
            sem=read(P11/f'runs/old/{k}/1/checked.json')['edges']
            n.extract('prior','01',parts,[candidate_receipt(parts,sem,'legacy')])
            before=n.checkpoint()['sha']
            brief=t.inputs(ev);q=n.action_read('prior','use',brief,mode=arm)
            require((q['text'],q['schema'])==t.spec(*job),'runtime mismatch')
            result=n.action_plan(q,brief,r['output'])
            require(not result['can_authorize'] and n.checkpoint()['sha']==before,'action escalation')
            if arm=='action':
                legacy=scoring._without_note(read(P13.parent/f'G4_rc4_v1/runs/{ev}/G.json'))
                joint=n.reconcile_action(q,brief,r['output'],legacy)
                merged[ev]=[row['position'] for row in joint['locations']]
            rows=result['locations'];streams[arm][ev]=[item['position'] for item in rows]
            details[t.key(*job)]=dict(picked=streams[arm][ev],hints=sum(len(item['parents']) for item in rows))
    require(len(used)==len(list(HERE14.rglob('answer.json')))==len(list(HERE14.rglob('usage.json')))==14
         and not list(HERE14.rglob('unresolved.json')),'incomplete sessions')
    grades=scoring.report(streams)
    union={ev:list(dict.fromkeys(grades['old']['original_positions'][ev]+streams['action'][ev])) for ev in t.EV}
    # Additional diagnostic. Neither first-pass outputs nor primary comparator changed.
    combined=scoring.report(dict(direct=streams['direct'],action=union))['full']['action']
    operational=scoring.report(dict(direct=streams['direct'],action=merged))['full']['action']
    return dict(operational=operational,calls=len(used),charges=charges,total=total,details=details,preregistered=grades,
                posthoc_union=combined)
if __name__=='__main__':
    r=report()
    print(r['total'],r['charges'],{k:v for k,v in r['posthoc_union'].items() if k in ('rc5','rc7','selected')})
