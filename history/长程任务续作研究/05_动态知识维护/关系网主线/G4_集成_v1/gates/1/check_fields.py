from pathlib import Path
import json
from core import Network,digest
from copy import deepcopy

def run():
    root=Path(__file__).resolve().parents[3]
    def receipt(v,n):
        return json.loads((root/f'C_P2_Django_{v}/runs/T{n}/G3/result.json').read_bytes())
    project=Network('Django','A')
    for i in (1,2):
        project.hydrate(receipt('feedback_v2',i))
    before=digest(project.trace)
    stats={}
    for label,src in [('failed','T3_v1'),('identity','identity_v1'),('U','reverse_v1/runs/U/..')]:
        r=receipt(src,3) if label!='U' else json.loads((root/'C_P2_Django_reverse_v1/runs/U/T3/G3/result.json').read_bytes())
        child=deepcopy(project)
        delta=child.hydrate(r)
        assert child.export_g3()==r['state'] and len(child.fields)==13+len(delta)
        assert all(not child.read_for(k) for k in child.fields)
        assert digest(project.trace)==before
        stats[label]=dict(old=13,now=len(delta),source_complete=sum(d['after']['value']['complete'] for d in delta))
        if label=='failed':
            assert not delta and len(child.fields)==13
        else: assert len(delta)==11
    # The archived 2K fixture identifies A as superseded and E as current.
    import sys
    sys.path.insert(0,str(root/'C_P1c_执行_v1'))
    import runner
    c=next(x for x in runner.data(1)+runner.data(2) if x['id']=='2K')
    prev=runner.g.read(runner.RUN/'2K/G3/1/out.json')['state']
    row=dict(key='1',policy=['D'],evidence=[['A','E']],context=[])
    st=runner.network(runner.task(c,2),prev,lambda *_:dict(read=[],items=[row]))
    assert 'A' in st['events'][-1]['replaced'] or 'A' not in runner.network.__globals__['active_ids'](st['archive'])
    graph=Network('mixed','A')
    graph.archive={x['id']:x for x in st['archive']}
    graph.begin('controlled',2)
    seen=set(st['reread']+st['events'][-1]['arrivals'])
    old=set(graph.archive)-runner.network.__globals__['active_ids'](st['archive'])
    mixed=graph.stage_group(('2K','mixed'),row,seen,old)
    assert not mixed['complete'] and mixed['groups']==[dict(group=['A','E'],missing=['A'])]
    graph.commit()
    n=Network('scope','A')
    n.begin('1',1)
    k=('published','value')
    n.put(k,85,['original'],scope='all')
    n.commit()
    n.begin('2',2)
    n.put(k,85,['remaining'],scope='A')
    n.commit()
    assert n.read_for(k,'A') and not n.read_for(k,'all') and not n.read_for(k)
    assert n.at(k,1)['sources']==['original']
    n.begin('3',3)
    n.put(k,85,['changed'],status='pending')
    n.cite('example','3','4')
    n.abort()
    assert n.read_for(k,'A') and not n.waiting
    print('G3 locator groups and scope',stats,mixed)
    return dict(legacy=stats,mixed=mixed,narrowing=n.trace)
