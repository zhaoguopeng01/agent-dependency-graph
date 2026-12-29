"""Locked historical inputs. Offline tests do not extend experiment denominators."""
from run4 import *
def checks():
    # Preservation of two identical calls at distinct coordinates.
    v=read(saved(9,'G'))['input']
    s=evidence(v)['R3.4']
    assert s[160:264]==s[523:627] and 'train_loader' in s[160:264]
    assert {a for a,b,t in units(s) if 'train_loader' in t}>={160,523}
    # Restore every prior view. Distinguish archived from current references.
    for k in [3,9,13]:
        r=read(saved(k,'G'));n=Graph(r['case']);audit={}
        for j in range(1,r['t']+1):
            f=read(saved(stepnum(r['case'],j),'G'))
            n.take(f['input'],j);audit[j]=f['current']
            n.attach(f['work']['body'],f['work']['source_ids'],j)
            assert fmt(n.n.trace)==fmt(f['trace'])
            assert all(n.current_at(t)==v for t,v in audit.items())
            assert not n.n.get(('review',str(j)))
            assert all(c.startswith(str(j-1)+'@') for ids in audit[j].values() for c in ids)
    # Shared draft and equal cue packet in the two branches, distinct tasks and written instructions.
    a,b=[read(saved(j,'G')) for j in (2,3)]
    assert a['prev']==b['prev'] and a['packet']==b['packet']
    assert a['input']['当前任务']!=b['input']['当前任务']
    # Stress the auxiliary budget with copies of the same location in memory.
    v=a['input']
    dummy=render(v,a['packet']['工作用语原件定位']*25,[],{}, {})
    assert '超额' in dummy['核对附注'] and a['input']==v
    # No annotation grants operational permission. Exact artifact and source offsets survive.
    for k in ALL:
        r=read(saved(k,'G'))
        for event in r['trace']:
            for entry in event['patch']:
                domain,name=entry['key']
                if domain not in ('source','family'):assert entry['after']['status']=='pending'
        assert not r['unbound']
    return dict(offsets=[[160,264],[523,627]],prior_views='ok',scope_packet_equal=True,fallback='exercised offline',auto_grants=0)
if __name__=='__main__':print(checks())
