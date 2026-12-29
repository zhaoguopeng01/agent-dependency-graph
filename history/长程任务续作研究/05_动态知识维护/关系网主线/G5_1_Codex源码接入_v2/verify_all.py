"""Post-review robustness check. Keep the paired v2 comparison separate."""
from pathlib import Path
import statistics,json,sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from check import record,overall,compare,checksum,sha,Revision
def robust(track):
    compare('r1_'+track+'_A','r1_'+track+'_D')
    a,d=[record('r1_'+track+'_'+v) for v in ('A','D')]
    for o in (a,d):
        assert o['runner']==sha(ROOT/'experiment_r1.py')
        assert o['isolation']['binary']==json.loads((ROOT/'binaries.json').read_bytes())['research']
    ids=json.loads((ROOT/'identifiers.json').read_bytes())[track]
    assert len(d['feed'])==len(ids)==len(set(ids))
    assert all(x.startswith('call_') for x in ids)
    original=record('p2_'+track+'_D')
    assert d['commands']!=original['commands'] and len(d['commands'])==len(original['commands'])+2
    engine=Revision(track)
    active=None;current=[];anchors=[];events=[];instances=0
    for i,h in enumerate(d['feed']):
        q=d['requests'][i+1]
        assert h['frame']['call']==ids[i]==q['outputs'][-1][0]
        assert h['frame']['thread']==d['thread'] and h['frame']['turn']==d['turn']
        assert d['requests'][i]['t']<h['t']<=h['done']<q['t']
        if i==0:
            assert h['record']=={} and not q['views']
            continue
        z=h['record']
        assert h['frame']['queue']==z['frame']['published']
        msg,g=engine.handle(z['frame'])
        assert msg==h['new'] and g['head']==z['head'] and g['proof']==z['proof']
        if msg:
            events.append(i);current.append(msg);active=msg;anchor=ids[i]
        assert not q['extra_g']
        if active:
            assert [x[1] for x in q['views']]==[active] and h['views']==[{'text':active,'anchor':anchor}]
            slot=q['views'][0][0]
            assert q['non_g'][slot-1][0]=='function_call_output'
            assert q['outputs'][sum(x[0]=='function_call_output' for x in q['non_g'][:slot])-1][0]==anchor
            instances+=1
        else:assert not q['views']
    assert current==[h['new'] for h in original['feed'] if h['new']]
    assert len(current)==6 and instances==len(ids)-5 and not d['requests'][0]['views']
    print('PASS',track,events,instances,'non-stale')
    return dict(requests_each=len(d['requests']),events=events,active=instances,stale=0,
                no_evidence=len(d['requests'])-instances,
                total_bytes={x['arm']:sum(q['body_bytes'] for q in x['requests']) for x in (a,d)})
if __name__=='__main__':
    checksum('r1.sha256')
    if '--first' in sys.argv:
        robust('plugin')
    else:
        assert overall()==json.loads((ROOT/'metrics.json').read_bytes())
        data={k:robust(k) for k in ('plugin','tag')}
        if '--save' in sys.argv:
            with (ROOT/'robust.json').open('x') as f:json.dump(data,f,indent=1)
        assert data==json.loads((ROOT/'robust.json').read_bytes())
        if (ROOT/'SHA256SUMS').exists():checksum('SHA256SUMS')
        print('Offline replay passed')
