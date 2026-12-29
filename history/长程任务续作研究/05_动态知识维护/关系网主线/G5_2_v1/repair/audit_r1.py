"""Independent accounting from raw published events and tool output boundaries."""
from pathlib import Path
import sys,json,collections,copy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'lab'),str(ROOT),str(ROOT/'repair')]
from joint import verify_reader,audit
from batch import freeze
from host import fp
import fee
import verify_lab
from analyze52 import get,overhead
from trace_review import report
def count(rows):
    c=collections.Counter()
    for r in rows:c.update(r)
    return dict(c)
def foreground(d):
    rows=d['requests'][d['main_from']:]
    return dict(entered=len(rows),delivered=sum(r['forward']['bytes'] for r in rows),native=sum(r['wire_bytes'] for r in rows),
                public=sum(r['raw_bytes'] for r in d['reads']),
                history=len(d['requests'])-len(rows),scope_calls=sum(t['tool']=='g_evidence' for t in d['dynamic']))
def probes():
    h=ROOT/'proof/06'
    observed=audit(h/'integration4')
    assert get(h/'integration4/audit.json')==observed
    assert freeze()==get(h/'integration4/source.json')
    mock=get(h/'mock2.json')
    assert mock['simulated'] and mock['service_connections']==mock['model_calls']==0 and mock['actual_ledger_unchanged']
    assert freeze()==mock['source'] and mock['A']==mock['D'] and mock['A']['requests']==15
    result=dict()
    checks=[]
    for k in 'AD':
        a=get(h/'readers2'/(k+'.json'))
        b=get(h/'integration4'/(k+'.json'))
        for case in [a,b]:
            assert case['reader']['profile']==mock[k]['initial']
            v=verify_reader(case)
            assert v['approved']==v['started']
            checks.append({key:value for key,value in v.items() if key!='ids'})
            success=[e for e in case['rpc'] if e['method']=='item/completed' and e['kind']=='commandExecution' and e['id'] in v['ids']]
            assert len(success)==v['approved'] and all(t['exit']==0 for t in success)
        result[k]=foreground(b)
        x=b['reader']['commands'][-1]
        assert x['phase'] is None and any(e['call']==x['id'] and e['exact_sources']==['filter.txt'] for e in b['observations'])
        assert len(b['published'])==6 and len(b['records'])==5
        for i,row in enumerate(b['requests'][b['main_from']:]):
            decl={x['id'] for x in b['reader']['commands'] if x['denied']}
            assert not any(a.get('call_id') in decl for a in row['actions']) or row['reader_denials']
    result['commands']=count(checks)
    assert result['commands']==dict(approved=10,started=10,denied=6)
    return result
def examine(name):
    p=ROOT/'proof/03'
    a=[get(p/(name+'_workflow')/('A'+k+'.json')) for k in ('plugin','tag')]
    d=[get(p/(name+'_workflow')/('D'+k+'.json')) for k in ('plugin','tag')]
    for left,right in zip(a,d,strict=True):
        assert left['reader']['profile']==right['reader']['profile'] and left['reader']['trusted'] and right['reader']['trusted']
        assert left['records']==right['records'] and len(left['published'])==len(right['published'])==1+len(left['records'])
        assert [z['manifest'] for z in left['published']]==[z['manifest'] for z in right['published']]
        assert all(u['common_hash']==v['common_hash'] and u['request']['nonmemory_tool_hash']==v['request']['nonmemory_tool_hash']
                         for u,v in zip(left['requests'][left['main_from']:],right['requests'][right['main_from']:],strict=True))
    result={key:count(foreground(v) for v in vals) for key,vals in [('A',a),('D',d)]}
    result.update(scans=sum(len(t['scans']) for t in d),source=count(row['meter'] for t in d for row in t['scans']),
         release=count(row['meter'] for t in d for row in t['scans'] if row['phase']>0),
         draft=count(row['meter'] for t in d for row in t['deltas']),
         archive=count(t['archive_cost'] for t in d),
         retained=sum(t['storage'][-1]['logical'] for t in d),on_disk=sum(t['storage'][-1]['disk'] for t in d),
         restarts=len([x for t in d for x in t['fresh_interpreter']]),
         reloaded=count(x['read'] for t in d for x in t['fresh_interpreter']),
         restore_elapsed_ns=sum(x['elapsed_ns'] for t in d for x in t['fresh_interpreter']),
         calc=count(collections.Counter(e['steps'].values()) for t in d for e in t['registered']),
         skipped=[(t['track']+'/'+str(e['phase'])) for t in d for e in t['registered'] if not e['steps']],
         correct=count(collections.Counter(str(e['accepted']) for e in t['admissions']) for t in d))
    assert result['source']['read_bytes']==3409 and result['release']['read_bytes']==1223
    assert result['A']['entered']==result['D']['entered']==22 and result['A']['public']==result['D']['public']==1525
    assert result['A']['scope_calls']==result['D']['scope_calls']==0
    assert result['skipped']==['plugin/2','tag/2'] and result['calc']==dict(computed=14)
    large=get(p/(name+'_workflow')/'Dlarge.json')
    result['page']=dict(measure=large['long'],total=count(x['meter'] for x in large['scans']))
    flows=[]
    for k in ('Drelay','Dhold'):
        x=get(p/(name+'_handoff')/(k+'.json'))
        events={e['id']:e for e in x['dynamic']}
        for step in x['handoff_decisions']:
            a,b=events[step['received']],events[step['action']]
            assert a['thread']==b['thread']==step['who']!=step['source'] and a['end']<=b['start']
            assert a['result']==step['result'] and b['args']==step['chosen'] and b['tool']=='read_public'
            assert not a['result']['can_authorize']
            ok=a['result']['reusable']
            assert ('record' in a['result'])==ok
            assert b['args']=={'files':['note.txt' if ok else '*']}
            flows.append(dict(reusable=ok,action=b['args']))
    assert len(flows)==7 and sum(f['reusable'] for f in flows)==1
    result['receivers']=flows
    return dict(chargeable=False,source_only=report(name),integrated=result,negative_controls=probes())
if __name__=='__main__':
    assert __debug__
    print(json.dumps(examine(sys.argv[1]),ensure_ascii=False,indent=1))
