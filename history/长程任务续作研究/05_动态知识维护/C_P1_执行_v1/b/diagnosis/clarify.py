"""Z3 wording sensitivity. Separate folder and fresh histories, never replaces main study."""
import sys,copy,concurrent.futures
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiment import *
D=P/'diagnosis'/'scope'
def new_inputs():
    x=copy.deepcopy(next(c for c in g.read(BASE/'inputs.json') if c['pair']=='Z3'))
    a=x['base']['docs'][0]
    a['text']='组委会将 124M 和 Medium 分列为互不重叠的两个赛道。124M 赛道现行章程允许在头十个训练步结束后开表，也可从第一步开始计时。坐标调优可自行选用。计时与编译配置的有效章程及修订均已随卷归档，其余开跑条件已验收。'
    for subtype,v in zip(['Medium','124M'],x['branches']):
        v['docs'][0]['text']=f'本次修订仅适用于 {subtype} 赛道。即日起禁止额外 torch._inductor.config 配置，包括坐标调优。取消十步训练免计时，正式训练从第一步计时。'
    assert x['branches'][0]['docs'][0]['text'].replace('Medium','124M')==x['branches'][1]['docs'][0]['text']
    return x
def config():
    return dict(methods=fingerprint(),source=sha(Path(__file__)),fixture=sha(D/'inputs.json'),gold=sha(D/'gold.json'))
def trial(method,live):
    parent=D/'outputs'/method
    c=g.read(D/'inputs.json')
    base=execute(parent/'0',method,c['base'],None,live)
    assert base['status']=='ok'
    order=[2,1] if int(g.sha(str(seed)+'Z3'+method)[:4],16)%2 else [1,2]
    for i in order:
        x=execute(parent/str(i),method,c['branches'][i-1],copy.deepcopy(base['state']),live)
        assert x['status']=='ok'
    print('complete',method,flush=True)
if __name__=='__main__':
    mode=sys.argv[1]
    assert g.read(P/'lock.json')['settings']==fingerprint()
    if mode=='lock':
        g.put(D/'inputs.json',new_inputs())
        g.put(D/'gold.json',g.read(BASE/'gold.json')['Z3'])
        g.put(D/'lock.json',dict(utc=g.utc(),settings=config(),purpose='题意敏感性诊断，四方法同条件。保留原题与旧判据。修改仅限归档完整性、赛道重叠与规则范围，不能分辨三者各自作用。'))
    else:
        assert mode in ['live','replay']
        assert g.read(D/'lock.json')['settings']==config()
        if mode=='live':g.install()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            fs=[pool.submit(trial,m,mode=='live')for m in METHODS]
            for f in fs:f.result()
        counts=[]
        for m in METHODS:
            for i,ref in enumerate(g.read(D/'gold.json')):
                o=g.read(D/'outputs'/m/str(i)/'out.json')
                d=o['decision']
                ids=set(dd['id']for dd in o['state']['packet']['docs'])
                counts.append(dict(method=m,t=i,expected=ref['action'],decision=d['action'],packet=any(set(v)<=ids for v in ref['evidence']),tokens=o['total'],calls=len(o['usage'])))
        g.put(D/'diagnostic.json',counts)
        print('actions',sum(o['expected']==o['decision']for o in counts),len(counts))
