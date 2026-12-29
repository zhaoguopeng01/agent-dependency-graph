"""Cross-check only archived qual4 and proof/05/final. No source imports."""
import json,hashlib
from pathlib import Path
from collections import Counter
base=Path(__file__).resolve().parents[1]
q=base/'proof/03'
f=base/'proof/05/final'
def obj(file):return json.loads(file.read_text())
def sig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
groups={s:q/('qual4_'+s) for s in ('native','workflow','handoff')}
r={}
manifest={}
assert __debug__
for suite,path in groups.items():
    manifests=obj(path/'outcomes.json')
    manifest[suite]=sig(path/'outcomes.json')
    for m in manifests:
        name=m['case']
        target=path/(name+'.json')
        assert target.parent==path and sig(target)==m['sha']
        assert name not in r
        r[name]=obj(target)
assert len(r)==28 and 'parity' in r
pins=obj(q/'qual4_pins.json')
final={s.split()[1]:s.split()[0] for s in (f/'pins.sha256').read_text().splitlines()}
common=pins.keys()&final.keys()
assert all(pins[k]==final[k] for k in common)
assert set(final)-common=={'lab/verify_lab.py'}
assert obj(f/'binary_check.json')['patch']==pins['build/changes.patch']
print('pinned',len(r),'incl parity',len(common),'common files',manifest)
cost=Counter()
gaps={}
for title in ('tag','plugin'):
    a,d=r['A'+title],r['D'+title]
    assert a['records']==d['records']
    assert [s['manifest'] for s in a['published']]==[s['manifest'] for s in d['published']]
    for branch,result in [('A',a),('D',d)]:
        cost[branch+'_ordinary_read_bytes']+=sum(x['raw_bytes'] for x in result['reads'])
        main=result['requests'][result['main_from']:]
        cost[branch+'_requests']+=len(main)
        cost[branch+'_wire_bytes']+=sum(x['wire_bytes'] for x in main)
    assert not any(e['tool']=='g_evidence' for e in d['dynamic'])
    cost.update({'archive_'+k:v for k,v in d['archive_cost'].items()})
    for z in d['scans']:
        cost['scans']+=1
        cost['scan_stat']+=z['meter'].get('stat',0)
        for k in ('body_reads','read_bytes'):
            cost['scan_'+k]+=z['meter'].get(k,0)
            if z['phase']>0:cost['main_'+k]+=z['meter'].get(k,0)
    cost['output_stat']+=sum(s['meter'].get('stat',0) for s in d['deltas'])
    cost['disk']+=d['storage'][-1]['disk']
    cost['logical']+=d['storage'][-1]['logical']
    for u in d['fresh_interpreter']:
        cost.update({'reopen_'+k:v for k,v in u['read'].items()})
        cost['fresh_interpreters']+=1
        cost['reopen_elapsed_ns']+=u['elapsed_ns']
    for z in d['coverage_checks']:
        if z['phase']>0:
            cost['main_basis_range_bytes']+=sum(s['meter']['range_bytes'] for s in z['plan']['items'])
    for step,out,ad in zip(d['registered'],d['records'],d['admissions'],strict=True):
        p=step['phase']
        assert out==ad['raw'] and p==out['revision']==ad['phase']
        assert step['stamp']==ad['stamp'] and step['sources']==ad['inputs']
        assert (ad['consumed'] is not None)==ad['accepted']
        raw=next(e['result']['material'] for e in d['dynamic'] if e['tool']=='read_public'
                  and e['result']['revision']==p and e['args']=={'files':[]})
        catalog=next(e['catalog'] for e in d['intake'] if e['phase']==p)
        generic={j['path'] for e in d['coverage_checks'] if e['phase']==p
                 for need in e['plan']['items'] for j in need['positions']}
        if title=='tag':
            if 'actor.txt' not in raw:
                assert p==4 and step['sources']==['@absence/actor.txt']
                assert 'actor.txt' not in d['published'][p]['manifest']
                continue
            fields={'actor.txt'}|({'003-01.txt'} if raw['actor.txt']=='empty_user' else
                                     {'003-03.txt','filter.txt','counts.txt'})
        else:
            fields={'enabled.txt'}|({'002.txt'} if raw['enabled.txt']=='off' else {'001.txt','003-02.txt'})
        assert fields<=set(step['sources']) and fields<=set(raw)
        assert fields<={z['path'] for z in catalog if z['kind']=='source'}
        keys=[z['id']+'@'+z['rev']+':' for z in catalog if z['path'] in fields and z['kind']=='source']
        assert any(all(k in view for k in keys) for e in d['requests'] for view in e['request']['views'])
        gaps[title+str(p)]=sorted(fields-generic)
print('nonempty-field diagnostics, required physical files outside generic lookup',gaps)
print('A and D full records. Do not add nested costs.',json.dumps(cost,sort_keys=True))
handoffs=Counter()
for key in ('Drelay','Dhold'):
    calls={x['id']:x for x in r[key]['dynamic']}
    for e in r[key]['handoff_decisions']:
        received,action=calls[e['received']],calls[e['action']]
        assert received['result']==e['result'] and received['end']<=action['start']
        assert received['thread']==action['thread']==e['who']!=e['source']
        assert e['chosen']==action['args'] and action['tool']=='read_public'
        v=e['result']
        assert not v['can_authorize']
        if v['reusable']:
            assert v['record']=={'action':[],'songCount':None} and e['chosen']=={'files':['note.txt']}
        else:
            assert 'record' not in v and e['chosen']=={'files':['*']}
        handoffs[v['state']]+=1
assert handoffs=={'verified':1,'review':6}
print('scripted decisions',handoffs)
d=r['Dchildren']
ids={x['thread'] for x in d['intake'] if x['parent']}
assert len(ids)==2
for who in ids:
    z,=[e for e in d['journals'] if e['thread']==who]
    assert z['child'] and z['assigned'] and not z['shared']
    assert len(z['receipts'])==2 and z['receipts']==[w['id'] for w in d['dynamic'] if w['thread']==who and w['turn']==z['turn']]
s=r['Dscience']
assert s['invalidation'][-1]['affected'][0]['from_state']=='review'
assert s['invalidation'][-1]['affected'][0]['state']=='changed'
assert s['rechecks'][-1]['state']=='conflict-review'
a=r['Dalternatives']
assert a['edits'][-1]['anchors'][0]['kind']=='draft'
assert a['trusted_reviews'][1]['depends']==[a['trusted_reviews'][0]['review']]
m={x['phase']:x['affected'] for x in a['invalidation'] if x['trigger']=='publication'}
assert m[2][0]['state']=='verified' and [t['state'] for t in m[3]]==['changed','changed']
legacy=obj(f/'legacy.json')
assert all((x['due'],x['stable'],x['extra'])==(71,244,27) for x in legacy['cohort'].values())
assert legacy['faults']['misrecorded/next']['prior_wrong']==4
assert legacy['faults']['misrecorded/next']['wrong']==0
assert (legacy['documents']['writes'],legacy['documents']['due'],legacy['documents']['stable'])==(29,18,117)
print('checks complete')
