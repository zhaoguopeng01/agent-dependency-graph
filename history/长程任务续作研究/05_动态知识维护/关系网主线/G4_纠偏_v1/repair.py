"""Read-only historical fork. A lexical binding never grants authority."""
from blind import *
from itertools import combinations
import time
AIM='工作用语、指代和省略条件先从本次任务的工作材料中查定义，辨清具体沿用哪一个属性，再考虑外部惯例。若有不同合理解释，写清每种解释下的后果及优先依据。区分当前方案是否可执行与是否已经执行，不把额外建议当成必须满足的要求。'
ROOT2=ROOT/'diagnostic'
def projection(x):
    net=Network('linked','AB')
    net.begin('definition',1)
    rows={}
    # Dictionary limited to administrative cross-reference language. No task values.
    for d in x['截至当前的原件']:
        head,_,body=d['text'].partition('\n')
        if ('｜工作指示｜' in head or '｜通用规范｜' in head) and '委托存档' not in head:
            rows[d['id']]=(head,body)
    for name,(h,s) in rows.items():
        net.put(('source',name),[h,s],[name])
    for target,(h,s) in rows.items():
        for source,(title,content) in rows.items():
            if source==target:continue
            label=title.split('｜')[-1].rstrip('】').split('.')[0]
            for term in re.findall(r'默认|常规|通用|基准|标准|原定|缺省|例外',label):
                if term in s:
                    net.link(('source',source),('usage',target+':'+term))
    pairs=[]
    for source in rows:
        for t in net.children(('source',source)):
            target,term=t[1].split(':')
            a,b=net.get(('source',source)),net.get(('source',target))
            v=dict(用语=term,可能的定义位置=[source,a[0],a[1]],使用位置=[target,b[0],b[1]])
            net.put(t,v,[source,target],status='pending',scope='定位')
            pairs.append(net.record(t)['value'])
    net.commit()
    assert net.links_at(len(net.trace))==dict(net.links)
    return pairs,net.trace
def build(k):
    r=read(spot(k,'G')/'receipt.json');v=r['visible']
    pairs,trace=projection(v)
    p=dict(核查原则=AIM);l=p if not pairs else dict(**p,可能的跨件指代仅按原文定位=pairs)
    return dict(P=final_prompt(v,p),L=final_prompt(v,l)),trace
def pins():
    return dict(parent=digest(LOCK),plan=digest(ROOT/'repair_plan.md'),code=digest(ROOT/'repair.py'),
         helper=digest(ROOT/'blind.py'),originals=[digest(spot(i,'G')/'receipt.json') for i in range(1,7)],
         client=tr.identity(),prompts={str(i):[sha(x) for x in build(i)[0].values()] for i in range(1,7)})
def diagnose(k,live):
    a=time.perf_counter();p,j=build(k);cpu=time.perf_counter()-a
    results={}
    for name in (('P','L') if k%2 else ('L','P')):
        fp=sha(p[name])
        if fp in results:continue
        dest=ROOT2/str(k)/fp
        if count(p[name])>=16384:raise ValueError('budget')
        z,b=call(dest,p[name],OUTPUT,live and not (dest/'usage.json').exists(),0)
        results[fp]=dict(writer=z,bill=b)
    out=dict(k=k,hashes={a:sha(v) for a,v in p.items()},unique=results,journal=j)
    if live:
        put(ROOT2/str(k)/'result.json',out)
        put(ROOT2/str(k)/'projection_time.json',dict(seconds=cpu))
    else:assert fmt(out)==fmt(read(ROOT2/str(k)/'result.json'))
    print(k,[r['bill']['count'] for r in results.values()],flush=True)
    return out
def anon():
    path=ROOT/'review';mapping={};rows={}
    for k in range(1,7):
        d=diagnose(k,False)
        for fp,a in d['unique'].items():
            r=read(spot(k,'G')/'receipt.json');code=sha(fp+'|'+str(k)+'|masked')[:10]
            rows[code]=dict(任务=r['id'],期次=r['t'],可见委托原件及本组上期稿=r['visible'],实际提交=a['writer'])
            mapping[code]=[k,[z for z in ('P','L') if d['hashes'][z]==fp]]
    put(path/'repair-mapping.json',mapping)
    put(path/'repair-blind.json',dict(sorted(rows.items())))
if __name__=='__main__':
    op,*args=sys.argv[1:]
    assert fmt(locked())+'\n'==LOCK.read_text()
    if op=='freeze':
        put(ROOT2/'lock.json',pins());print([len(set(v)) for v in pins()['prompts'].values()])
    else:
        assert pins()==read(ROOT2/'lock.json')
        if op=='live':tr.install()
        if op=='blind':anon()
        else:
            for k in map(int,args):diagnose(k,op=='live')
