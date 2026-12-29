"""G4-rc2.r1 presentation on frozen G4-C decisions. Preserve every source and row."""
from g4base import *
def scope_packet(h):
    from copy import deepcopy
    ans=deepcopy(h['packet'])
    old=ans.pop('原稿依赖复核')
    refs=[];items=[]
    for r in old['已核对位置']:
        if r['refs'] not in refs:refs.append(r['refs'])
        k=refs.index(r['refs'])
        assert (r['verdict']=='原义仍成立')==(r['equals']==r['now'])
        items.append(dict(文件=r['file'],行=r['line'],对象=r['subject'],仅核对字段=r['field'],
                条件旧值=r['equals'],当前值=r['now'],依据组=k,定位引文=r['quote']))
    ans['原稿依赖复核']=dict(使用范围='旧引文仅供定位。仅比较所列字段，不能据此认定整段仍成立。',字段=items,依据表=refs,单路待核=old['单路候选仅供回查'])
    return ans
def check():
    h,orig=t01()
    pkt=scope_packet(h)
    r=pkt['原稿依赖复核'];out=r['字段']
    assert len(out)==len(orig) and '原义仍成立' not in fmt(r)
    for o,z in zip(orig,out):
        assert (z['文件'],z['行'],z['对象'],z['仅核对字段'],z['条件旧值'])==anchor(o)
        assert o['now']==z['当前值'] and o['quote']==z['定位引文'] and r['依据表'][z['依据组']]==o['refs']
    assert sum(z['条件旧值']!=z['当前值'] for z in out)==2
    return dict(n=len(out),changed=2,refs_exact=True,blanket_labels=0,before=h['packet_tokens'],after=count(pkt),writer_run=False),pkt
if __name__=='__main__':
    x,y=check();put(ROOT/'baseline/r1.json',x);put(ROOT/'baseline/packet.json',y);print(x)
