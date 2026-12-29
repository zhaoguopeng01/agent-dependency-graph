"""Check local eligibility summaries offline. No network, runner, project code or model."""
from task_audit import REV, ROOT, topology
import json
from graphlib import TopologicalSorter

def load(name):
    obj=json.loads((ROOT/f'task_{name}.json').read_bytes())
    assert obj['revision']==REV
    return obj

def verify():
    assert __debug__
    m=load('metadata')
    c=load('coverage')['repos']
    assert len(m['sources'])==26 and len(c)==len(m['repos'])==7
    assert sum(d['N'] for d in c.values())==98 and sum(d['all_edges'] for d in c.values())==110
    tested=files=both=0
    for repo,raw in m['repos'].items():
        r=c[repo]
        assert topology(raw)=={k:v for k,v in r.items() if k!='public_test_counts'}
        nodes={i for i,v in raw['nodes'].items() if v['graded']}
        graph={n:set() for n in nodes}
        for a,b,t,s,o in raw['edges']:
            if a in nodes and b in nodes and (t,s,o)==('FUNC','Strong','dependencies'):graph[b].add(a)
        layers={}
        for n in TopologicalSorter(graph).static_order():
            layers[n]=max((layers[p] for p in graph[n]),default=0)+1
        assert (len(nodes),max(layers.values()),sum(len(v) for v in graph.values()))==(r['N'],r['depth'],r['strong_graded'])
        if 'public_test_counts' not in r:continue
        sample=load('counts_'+repo.split('_')[1])
        assert sample['repo']==repo and sample['counts']==r['public_test_counts']
        assert set(sample['counts'])==nodes
        n=0
        for i,v in sample['counts'].items():
            assert set(v['sha256'])==set(raw['nodes'][i]['bytes'])
            assert all(len(h)==64 for h in v['sha256'].values())
            files+=len(v['sha256'])
            for kind in ['fail_to_pass','none_to_pass','pass_to_pass']:
                before,after=v[kind]
                assert before>=after>=0
            n+=int(v['fail_to_pass'][1]+v['none_to_pass'][1]>0 and v['pass_to_pass'][1]>0)
        both+=n;tested+=len(nodes)
        print(repo,n,len(nodes))
    assert (tested,files,both)==(45,86,42)
    assert len(load('spec_index')['sources'])==9
    print('OK: 7 repositories, 98 graded milestones, 110 effective dependencies, 45 screened, 42 with both test types')
if __name__=='__main__':verify()
