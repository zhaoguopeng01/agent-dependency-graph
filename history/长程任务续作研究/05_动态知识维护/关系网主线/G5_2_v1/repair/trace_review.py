"""After-the-fact audit. Never expose this helper, expected sources or scores to G or Codex."""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'lab')]
from analyze52 import grade,totals
from workflow52 import review_plan
from g52 import G52,fp
from batch import sha
def get(p):return json.loads(p.read_bytes())
def track(folder,k,*,rerun):
    p=ROOT/'proof/03'/(folder+'_workflow')/('D'+k+'.json')
    d=get(p)
    # Replay with G alone. No admission rules, no proposed records,
    # no baseline answers, no tools, no classifier of business relevance.
    first=d['task']
    prefix=next(x['result']['material'] for x in d['dynamic'] if x['tool']=='read_public' and x['args']['files']==['archive/operations.md'])
    truth=grade(k,d['records'])
    ret=[]
    for i,period in enumerate(truth['periods'],1):
        raw=next(x['result']['material'] for x in d['dynamic'] if x['tool']=='read_public' and x['args']['files']==[] and x['issued']==i)
        material={**prefix,**raw}
        expected=set(period['required_refs'])
        needed=expected&raw.keys()
        missing=expected-raw.keys()
        run=next(x for x in d['coverage_checks'] if x['phase']==i)
        observed=run['plan']
        entries=observed['items']
        assert not observed['can_authorize'] and all(x['state']!='verified' for x in entries)
        hits={x['path'] for t in entries for x in t['positions']}&raw.keys()
        proposed={x['path'] for t in entries for x in t['positions'] if 'via' in x}
        for t in entries:
            for x in t['positions']:
                if 'via' in x:
                    h=x['via']
                    assert h['path'] in material and x['path'] in material
                    assert x['path'] in '\n'.join(material[h['path']].splitlines()[h['lo']-1:h['hi']])
        flags=set(z for t in entries for z in t['issues'])
        directory=next(x for x in d['intake'] if x['phase']==i)
        assert directory['basis']==fp(observed)
        fields={x['path'] for x in directory['catalog'] if x['kind'] in ('source','absence')}
        assert expected<=fields
        if rerun:
            g=G52(scope='standalone')
            for name,text in material.items():g.publish(name,1,text)
            rep=review_plan(g,first)
            found={x['path'] for row in rep['items'] for x in row['positions']}&raw.keys()
            assert not g._ephemeral and not g.x['reviews'] and not rep['can_authorize']
            assert found==hits and {x['path'] for row in rep['items'] for x in row['positions'] if 'via' in x}==proposed
            assert all(x['state']!='verified' for x in rep['items'])
            assert flags=={z for t in rep['items'] for z in t['issues']}
            assert 'potential-conflict' not in flags
            assert ('unresolved-reference' in flags)==bool(missing)
            assert not needed-hits and 'note.txt' not in hits
        ret.append(dict(track=k,phase=i,expected=sorted(expected),physical=sorted(needed),unavailable=sorted(missing),candidate=sorted(hits),
                    pointer_only=sorted(proposed),needed_not_located=sorted(needed-hits),beyond_minimum=sorted(hits-needed),
                    flags=sorted(flags),auto_cost=totals(entries,'meter'),duration_ns=run['elapsed_ns']))
    return ret
def report(folder,rerun=True):
    out=[x for k in ('plugin','tag') for x in track(folder,k,rerun=rerun)]
    effective=[x for x in out if x['physical']]; assert len(effective)==8 and len(out)==9
    coverage=dict(periods=len(effective),complete=sum(not x['needed_not_located'] for x in effective),
           minimum=sum(len(x['physical']) for x in effective),located=sum(len(set(x['candidate'])&set(x['physical'])) for x in effective),
           candidates=sum(len(x['candidate']) for x in effective),beyond=sum(len(x['beyond_minimum']) for x in effective),
           pointer_only=sum(len(x['pointer_only']) for x in effective),
           complete_without_pointers=sum(not (set(x['physical'])-(set(x['candidate'])-set(x['pointer_only']))) for x in effective),
           conflicts=sum('potential-conflict' in x['flags'] for x in out),all_cost=totals(out,'auto_cost'))
    return dict(group=folder,qualified_only=False,overall=coverage,periods=out)
if __name__=='__main__':
    assert __debug__
    older=report('qual4',False);latest=report(sys.argv[1])
    assert older['overall']['complete']==0 and latest['overall']['complete']==8
    print(json.dumps(dict(before=older,after=latest),ensure_ascii=False,indent=1))
