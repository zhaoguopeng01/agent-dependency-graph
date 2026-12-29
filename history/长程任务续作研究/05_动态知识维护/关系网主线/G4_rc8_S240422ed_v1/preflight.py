"""Non-scored transport and material capacity probe on unrelated artificial text."""
from pathlib import Path
import sys,json
P=Path(__file__).resolve().parent
sys.path[:0]=[str(P.parents[1]/'B_第三批_执行_v1'),str(P.parent/'G4_rc8_v1')]
import trial3 as tr
from codec8 import tokens,sha
def probe(live):
    if live:tr.install()
    x='模拟仓单，编号、批号和件数。仅供系统容量检查，不涉及任何实际物品。\n'
    for i in range(2000):
        y=f'W{i:04d} C{i%31:03d} {i+10}\n'
        if len(x)>38000:break
        x+=y
    while tokens(x)>16360:x=x.rsplit('\n',2)[0]+'\n'
    assert 16000<tokens(x)<16384
    q='读取下列非评分模拟仓单。只填首、末两行编号（含 W）及其件数之和，忽略批号。\n'+x
    raw,bill=tr.isolated(q,tr.bridge.obj(first=tr.bridge.STR,last=tr.bridge.STR,total={'type':'integer'}),P/'qa/probe',not live)
    n=len(x.splitlines())-2
    assert json.loads(raw)==dict(first='W0000',last=f'W{n:04d}',total=20+n)
    assert bill['window']>=128000 and bill['input']>15000
    print('transport ok',tr.identity(),tokens(x),bill)
if __name__=='__main__':probe(sys.argv[1:]==['live'])
