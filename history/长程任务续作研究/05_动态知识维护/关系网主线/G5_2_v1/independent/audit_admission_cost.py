"""Independent reconciliation of gate2 public-body reads and legacy decisions.
Read v3 released fields and original actions only. No network or app calls.
"""
from pathlib import Path
import sys,tempfile,json,hashlib
from collections import Counter
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
tempfile.tempdir=str(HERE)
import gate2
from watch52 import FileWatch
from g52 import fp

def replay(case,republish):
    read=FileWatch._read
    spans=[]
    def count(self,k,s):
        data=read(self,k,s)
        spans.append((k,len(data)))
        return data
    with patch.object(FileWatch,'_read',count):
        v=gate2.replay(case,republish=republish)
    data=gate2.get(gate2.V3/'records'/(case+'.json'))
    actions=[e['args'] for e in data['actions'] if e['tool']=='submit_revision']
    observations=[e['receipt']['material'] for e in data['actions'] if e['tool']=='read_public']
    assert [e[0] for e in spans]==[k for s in v['scans'] for k in s['read']]
    m=v['metrics']['watch']
    assert m['body_reads']==len(spans) and m['read_bytes']==sum(n for _,n in spans)
    counts=Counter()
    if case.endswith('_d'):
        for item in data['feed']:
            counts.update(item['opened'])
        assert len(data['feed'])==len(v['scans'])
    covered=valid=0
    for i,(a,b,r) in enumerate(zip(actions,observations,v['rows'],strict=True),1):
        assert r['actual']==a and r['raw_hash']==fp(a) and r['recovered'] and r['phase']==i
        fields={t['source']:t['field'] for t in r['packet']}
        assert set(fields)==set(r['input_names'])
        if 'enabled.txt' in b:
            active=b['enabled.txt']=='on'
            expected=['register','scan'] if active else []
            required={'enabled.txt'} | ({'001.txt','003-02.txt'} if active else {'002.txt'})
            number=None
        else:
            subject=b['actor.txt']
            expected=['hold'] if subject=='missing' else ['report']
            required={'actor.txt'}
            if subject=='missing':
                assert fields['actor.txt']=={'present':False}
                number=None
            elif subject=='empty_user':
                assert fields['actor.txt']['present'] and fields['actor.txt']['accessible']==[]
                required.add('003-01.txt')
                number=0
            else:
                assert subject=='background' and b['filter.txt']=='one'
                number=int(b['counts.txt'].split('_')[0][1:])
                required|={'counts.txt','filter.txt','003-03.txt'}
                assert fields['counts.txt']['A']==number
        assert required<=set(fields)
        covered+=1
        good=(a['revision']==i and a['action']==expected and a['songCount']==number and required<=set(a['refs']))
        valid+=int(good)
        assert r['accepted']==r['available']==good
    stable_reads=sum(len(s['read']) for s in v['scans'] if not s['removed'] and not s['changed'])
    assert stable_reads==0
    out=dict(case=case,delivery_count=len(actions),required_source_coverage=covered,
             accepted=valid,blocked=len(actions)-valid,frames=len(v['scans']),
             repeated_body_reads=stable_reads,reads=len(spans),source_bytes=m['read_bytes'],
             entry_stats=m['stat'],archive_counters=v['metrics']['store'],
             final_archive=v['metrics']['storage'][-1],elapsed_ns=v['metrics']['total_ns'])
    if counts:
        out.update(previous_queue=counts['TASK_QUEUE.md'],previous_body=sum(counts.values())-counts['TASK_QUEUE.md'])
    return out

def verify():
    assert __debug__
    cases=['run1_a','run1_d','run2_a','run2_d','repeat_a','repeat_d']
    runs=[replay(case,False) for case in cases]
    orig=[r for r in runs if r['case'] in ('run1_d','run2_d')]
    full=[replay(r['case'],True) for r in orig]
    assert [r['accepted'] for r in runs]==[4,4,3,3,5,3]
    def totals(group):
        return {k:sum(r[k] for r in group) for k in ['previous_queue','previous_body','reads','source_bytes',
                'entry_stats','repeated_body_reads','frames','accepted','blocked','required_source_coverage']}
    first=totals(orig);each=totals(full)
    assert (first['previous_queue'],first['previous_body'],first['reads'],each['reads'])==(36,108,18,54)
    return dict(files={name:hashlib.sha256((HERE.parent/name).read_bytes()).hexdigest() for name in
              ('gate2.py','watch52.py','lab/typed.py','admission52.py','vault52.py')},
             original_d_changed_files=first,original_d_republish_all=each,shadow=runs,all_files=full)
if __name__=='__main__':print(json.dumps(verify(),indent=2))
