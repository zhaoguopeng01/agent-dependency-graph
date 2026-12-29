"""Exploratory reader-only diagnostic. Fixed T6.2, no new maintenance and no changes to primary outputs."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import sys,random
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiment import *
D=P/'diagnosis'/'handoff'
base=RUN/'T6/G2/2/out.json'
def fixture():
    assert fingerprint()==g.read(P/'lock.json')['settings']
    r=g.read(base)['state']['packet']
    assert g.read(RUN/'T6/G2/2/reader/request.json')==g.bridge.request('G',READER+'\n'+g.fmt(r),READER_SCHEMA)
    old=r['note']
    revised=old.replace('但旧单的临时覆盖不自动延续到第二次预演；即使续用，','主管本次已明确再次按试样单执行，').replace('请先取得明确适用于第二次预演的正式参数指示','请取得兼容的修订参数指示').replace('C 的临时覆盖仅限上一次预演；要求再次照单执行，不能据此认定 C 已明确续用于第二次。即使确认续用，','旧指示未自动延续，但主管已明确要求本次再次照单执行。')
    assert '主管本次' in revised and '旧指示未' in revised and '请取得兼容' in revised
    variants={label:dict(r,note=note)for label,note in [('original',old),('bare',''),('scope',revised)]}
    order=[(i,arm)for i in range(3)for arm in variants]
    random.Random(8711).shuffle(order)
    return json.loads(g.fmt(dict(original=sha(base),source=sha(Path(__file__)),variants=variants,order=order,
        rule='仅改说明，原件、目标、顺序、接手提示及模型固定。三次独立重复。逐条判明第二次已指定、组合冲突、暂停且需修订参数。把当次是否指定本身列为未决为失败。允许因不兼容要求新的修订参数。')))
def execute_aux(mode):
    data=fixture()
    if mode=='lock':
        g.put(D/'lock.json',dict(time=g.utc(),fixture=data));return
    assert mode in ('live','replay') and data==g.read(D/'lock.json')['fixture']
    live=mode=='live'
    if live:g.install()
    def once(job):
        i,arm=job
        p=data['variants'][arm]
        folder=D/f'{arm}_{i}'
        text,u=g.isolated(READER+'\n'+g.fmt(p),READER_SCHEMA,folder,not live or (folder/'usage.json').exists())
        return dict(index=i,arm=arm,usage=u,answer=json.loads(text))
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(once,data['order']))
    assert len({r['usage']['thread']for r in results})==9
    g.put(D/'answers.json',results)
    print('Exploratory diagnostic only',len(results),sum(x['usage']['input']+x['usage']['output']for x in results))
if __name__=='__main__':execute_aux(sys.argv[1])
