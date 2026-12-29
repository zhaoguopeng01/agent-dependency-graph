"""Independent pointer audit. Read only qual5_workflow, trace_qual5 and integration4."""
from collections import Counter
from pathlib import Path
import json,hashlib
base=Path(__file__).resolve().parents[1]
wf=base/'proof/03/qual5_workflow'
joint=base/'proof/06/integration4'
def obj(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def raw_sha(body):return hashlib.sha256(body.encode()).hexdigest()
def record(p,entry):
    assert sha(p)==entry['sha']
    return obj(p)
# Only public fields determine the expected minimum. Do not infer it from any
# answer, reference log, issue flags, supplied counters or typed validator.
def minimum(track,fields):
    if track=='plugin':
        assert fields['enabled.txt'] in ('on','off')
        return {'enabled.txt'}|({'001.txt','003-02.txt'} if fields['enabled.txt']=='on' else {'002.txt'})
    assert track=='tag'
    actor=fields.get('actor.txt')
    if actor is None:return {'actor.txt'}
    assert actor in ('background','empty_user')
    return {'actor.txt'}|({'003-01.txt'} if actor=='empty_user' else {'003-03.txt','counts.txt','filter.txt'})

POLICY='archive/operations.md'
def restricted(a,d):
    for name in ('task','records'):
        assert a[name]==d[name]
    assert [x['manifest'] for x in a['published']]==[x['manifest'] for x in d['published']]
    return {k:{'main_calls':len(stage['requests'][stage['main_from']:]),
               'main_wire_bytes':sum(x['wire_bytes'] for x in stage['requests'][stage['main_from']:]),
               'public_read_bytes':sum(x['raw_bytes'] for x in stage['reads'])} for k,stage in [('A',a),('D',d)]}
def inspect(d,front=False):
    track=d['track']
    material={}
    observations=Counter()
    for e in d['dynamic']:
        if e['tool']=='read_public':
            assert e['result']['approved'] is False
            i=e['result']['revision']
            if e['args']['files']==[POLICY]:
                rule=e['result']['material'][POLICY]
            if not e['args']['files']:
                fields=e['result']['material']
                assert material.setdefault(i,fields)==fields
                observations[i]+=1
    assert [x['raw'] for x in d['admissions']]==d['records']
    assert all(x['accepted']==(x['consumed'] is not None) for x in d['admissions'])
    assert not d['readbacks']
    plans=[x for x in d['coverage_checks'] if x['phase']>0]
    basis=[x for x in d['dynamic'] if x['tool']=='g_evidence']
    assert len(basis)==(len(plans) if front else 0)
    rows=[]
    for i,z in enumerate(plans,1):
        assert z['phase']==i
        fields=material[i]
        required=minimum(track,fields)
        physical=required&set(fields)
        release=d['published'][i]
        assert {k:raw_sha(b) for k,b in {**fields,POLICY:rule}.items()}==release['manifest']
        catalogs=[{v['path']:v for v in x['catalog'] if v['kind']=='source'} for x in d['intake'] if x['phase']==i]
        catalog=catalogs[0]
        assert set(catalog)==set(release['manifest'])
        item,=z['plan']['items']
        pointers=item['positions']
        assert z['plan']['can_authorize'] is False and z['plan']['state']=='review'
        assert item['state']==('review' if physical else 'insufficient')
        assert 'potential-conflict' not in item['issues']
        paths={p['path'] for p in pointers}
        assert POLICY in paths and len(paths)==len(pointers) and 'note.txt' not in paths
        assert paths=={p for p in catalog if p in rule}|{POLICY}
        via={p['path'] for p in pointers if 'via' in p}
        candidate=paths-{POLICY}
        assert physical<=candidate
        if not physical:
            assert (track,i)==('tag',4) and 'unresolved-reference' in item['issues']
            assert 'actor.txt' not in candidate
            assert d['registered'][i-1]['sources']==['@absence/actor.txt']
        meter=item['meter']
        assert meter['reads']==len(paths-via)
        assert meter['characters']==sum(len(rule if name==POLICY else fields[name]) for name in paths-via)
        for p in pointers:
            name=p['path']
            assert p['head'][:24]==catalog[name]['rev']
            assert all(bundle[name]['rev']==p['head'][:24] for bundle in catalogs)
            assert p['lo']==p['hi']==1
            if 'via' in p:
                parent=p['via']
                assert parent['path']==POLICY and parent['head'][:24]==catalog[POLICY]['rev']
                assert name in rule and parent['lo']==parent['hi']==1
        if front:
            e=basis[i-1]
            assert e['args']=={'op':'basis'} and e['ok']
            zf=e['result'];sub,=zf['checks']
            assert zf['can_authorize'] is False and zf['unresolved']==1
            assert sub['state']==item['state'] and sub['issues']==item['issues']
            assert zf['state']=='review'
            actual={h['path']:h for h in sub['originals']}
            assert set(actual)==paths
            for name,h in actual.items():
                assert catalog[name]['id']==h['id'] and catalog[name]['rev']==h['rev']
                assert (h.get('reference_only') is True)==(name in via)
                assert not {'text','field','value','verified','accepted','action','songCount'}&h.keys()
                if name in via:
                    assert h['via']=={k:actual[POLICY][k] for k in ('id','rev','first','last')}
            included=next(t for t in d['requests'] if e['id'] in t['request']['output_ids'])
            assert included['phase']==i and included['actions'][0]['name']=='read_public'
            assert e['id'] in d['journals'][-1]['receipts']
        rows.append(dict(track=track,phase=i,expected=sorted(required),physical=sorted(physical),
                  unavailable=sorted(required-physical),candidate=sorted(candidate),pointer_only=sorted(via),
                  needed_not_located=sorted(physical-candidate),beyond_minimum=sorted(candidate-physical),
                  flags=item['issues'],auto_cost=meter,duration_ns=z['elapsed_ns']))
    return rows

def run():
    assert __debug__
    raw={k['case']:record(wf/(k['case']+'.json'),k) for k in obj(wf/'outcomes.json')}
    pair={k:record(joint/(k+'.json'),v) for k,v in obj(joint/'audit.json').items()}
    summary={}
    rows=[]
    for track in ('plugin','tag'):
        d=raw['D'+track]
        summary[track]=restricted(raw['A'+track],d)
        rows.extend(inspect(d))
    summary['integration4']=restricted(pair['A'],pair['D'])
    front=inspect(pair['D'],True)
    for x,y in zip([k for k in rows if k['track']=='tag'],front,strict=True):
        assert {k:x[k] for k in x if k!='duration_ns'}=={k:y[k] for k in y if k!='duration_ns'}
    # Compare supplied totals only after reconstructing the criteria independently.
    trace=obj(joint.parent/'trace_qual5.json')
    assert rows==trace['after']['periods']
    cost=Counter()
    stats=Counter()
    for z,w in zip(rows,trace['before']['periods'],strict=True):
        cost.update(z['auto_cost'])
        needed=set(z['physical']);located=set(z['candidate']);refs=set(z['pointer_only'])
        assert located-refs==set(w['candidate']) and w['expected']==z['expected']
        if not needed:continue
        stats.update(periods=1,complete=int(needed<=located),minimum=len(needed),located=len(needed&located),
            candidates=len(located),beyond=len(located-needed),pointer_only=len(refs),conflicts=0,
            complete_without_pointers=int(needed<=located-refs))
    assert {**dict(stats),'all_cost':dict(cost)}==trace['after']['overall']
    summary['physical_only']=dict(stats)
    summary['9_period_auto_meter']=dict(cost)
    summary['9_period_elapsed_ns']={'prior_trace':sum(t['duration_ns'] for t in trace['before']['periods']),
                   'this_run':sum(t['duration_ns'] for t in rows)}
    summary['joint_front_reference_only']=sum(len(z['pointer_only']) for z in front)
    summary['source_snapshots']={p.name:sha(p) for p in [wf/'outcomes.json',joint/'audit.json',joint/'source.json',joint.parent/'trace_qual5.json']}
    print(json.dumps(summary,indent=2))
if __name__=='__main__':run()
