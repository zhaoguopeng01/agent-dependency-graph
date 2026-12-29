"""Offline development only. Keeps a mixed group visible without asserting it proves the action."""
from links import *

def preserve(st):
    revised=copy.deepcopy(st)
    if st.get('fallback'):return revised
    original=st['packet']['note']
    if not original:return revised
    active=active_ids(st['archive'])
    mixed=[]
    for n,item in enumerate(st['events'][-1]['items'],1):
        background=set(item['context']) | (reference(item)-active)
        for group in item['evidence']:
            if background.intersection(group) and set(group)-background:
                mixed.append(dict(事项序号=n,原分组=group,已换版=sorted(set(group)-active),
                                  核对材料=sorted(set(group)&background&active)))
    if mixed:
        revised['packet']['note']=original+'\n以下原分组含旧版或核对材料，保留关联供追溯，不能直接作放行依据。'+g.fmt(mixed)
    return revised

def check(cases):
    # Controlled fixture, no reruns or gold injection into scored work.
    c=next(k for k in cases if k['id']=='2K')
    prev=g.read(RUN/'2K/G3/1/out.json')['state']
    def combined(_,prompt,schema):
        return dict(read=[],items=[dict(key='1',policy=['D'],evidence=[['A','E']],context=[])])
    raw=network(task(c,2),prev,combined)
    before=render_check(raw)
    assert before['unmentioned']==['E'] and before['mixed']==[['A','E']]
    updated=preserve(raw)
    assert updated['packet']==dict(raw['packet'],note=updated['packet']['note'])
    assert '"E"' in updated['packet']['note'] and '已换版":["A"]' in updated['packet']['note']
    assert render_check(raw)==before
    changes=[]
    for case in cases:
        for i in range(4):
            r=g.read(RUN/case['id']/'G3'/str(i)/'out.json')['state']
            if preserve(r)!=r:changes.append([case['id'],i])
    return dict(synthetic=dict(earlier=raw['packet']['note'],fixed=updated['packet']['note'],
                docs=[d['id'] for d in raw['packet']['docs']]),real_p1c_changed=changes)
if __name__=='__main__':
    z=check(data(1)+data(2))
    g.put(P/'guard.json',z)
    print(z)
