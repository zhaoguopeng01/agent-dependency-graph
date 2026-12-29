"""Pre-run comparisons, including a structural positive that cannot issue a permit."""
from pathlib import Path
import json,sys
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import *

def check():
    # Mock field values only. The locators are test fixture text in THIS file.
    # They prove readable record locations, never scientific facts or approval.
    here=Path(__file__).resolve()
    loc=lambda line:dict(path=str(here.relative_to(ROOT.parent)),lines=[line,line],sha256=filepin(here))
    fx=dict(snapshots=[pin([i,'fixture']) for i in range(4)],continuous=True,
            evidence={k:loc(i) for i,k in enumerate(EVIDENCE,8)},designer='fixture designer',
            reviewer='fixture reviewer',before_arm_outputs=True,events=[],
            short_search=dict(equal_access=True,uncapped=True,actual_previous=True,current_authority=True,
                              source_lookup=True,queries=['test instruction','test document']),
            changed=1,preserved=4,population=6,protected_neighbor=True,
            shared_obligations=True,same_access=True,action_vs_fact=True,cost_includes_upkeep=True,
            window_claim=False)
    for t in (3,4):
        fx['events'].append(dict(at=t,cause='C'+str(t),artifact='shared/early',downstream='out/'+str(t),
            task='duty'+str(t),test='check',error='wrong decision',unlisted=True,proof=loc(t),
            latest_and_draft_inadequate=True,short_search_inadequate=True,missing_fact='old datum',
            **{'from':1}))
    assert evaluate(fx)==[]
    long=dict(fx,window_claim=dict(proof=loc(5),archive=1001,window=1000,same_tokenizer=True,physical=True))
    assert evaluate(long)==[]
    failures=[]
    def refuses(label,c):
        try: fail=bool(evaluate(c))
        except (KeyError,TypeError,ValueError):fail=True
        assert fail,label
        failures.append(label)
    for k in ['continuous','before_arm_outputs','protected_neighbor','shared_obligations',
              'same_access','action_vs_fact','cost_includes_upkeep']:
        refuses(k,dict(fx,**{k:False}))
    for key in ('equal_access','uncapped','actual_previous','current_authority','source_lookup','queries'):
        refuses('search.'+key,dict(fx,short_search=dict(fx['short_search'],**{key:False})))
    for k in ('cause','artifact','downstream','task','at'):
        c=deepcopy(fx);c['events'][1][k]='other' if k=='artifact' else c['events'][0][k]
        refuses('duplicate-or-not-reused.'+k,c)
    for k in ('unlisted','latest_and_draft_inadequate','short_search_inadequate','missing_fact','error','test'):
        c=deepcopy(fx)
        for d in c['events']: d[k]=False
        refuses(k,c)
    refuses('same reviewer',dict(fx,reviewer='fixture_designer'))
    refuses('three stages',dict(fx,snapshots=fx['snapshots'][:3]))
    refuses('replayed stage',dict(fx,snapshots=[pin(0)]*4))
    refuses('no change',dict(fx,changed=0))
    refuses('half preserved',dict(fx,preserved=3))
    refuses('unknown majority',dict(fx,population=12))
    refuses('window fit',dict(long,window_claim={**long['window_claim'],'archive':999}))
    refuses('forced small window',dict(long,window_claim={**long['window_claim'],'physical':False}))
    refuses('different tokenizer',dict(long,window_claim={**long['window_claim'],'same_tokenizer':False}))
    for k in EVIDENCE:
        z=deepcopy(fx);del z['evidence'][k];refuses('no evidence.'+k,z)
    for k,v in [('lines',[0,3]),('sha256','0'*64),('lines',[3,999999])]:
        z=deepcopy(fx);z['events'][0]['proof'][k]=v
        refuses('invalid '+k+str(v)[:12],z)
    held={}
    for k,rec in registry().items():
        for ref in rec['refs']: fixed(ref)
        try:admit(k,'advantage')
        except ValueError as ex:held[k]=str(ex)
        else:raise AssertionError(k)
    assert not admit(REGRESSION,'regression')['comparative']
    assert 'fixture' not in registry()
    legacy=json.loads((ROOT/'G4_rc9_v1/controls.json').read_bytes())['admission']
    for project in ('S','BLOOM'):
        g=legacy[project]['gate']
        assert g['sampled_shortcut'] and not any(g[k] for k in ('natural_propagation','multi_task_reuse','difficult_long_archive'))
    return dict(positive_schema_only=2,blocked=len(failures),negative_checks=failures,denied_advantage=held,
                allowed_regression=[REGRESSION],granted_comparative=[])
if __name__=='__main__': print(json.dumps(check(),indent=1,ensure_ascii=False))
