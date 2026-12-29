"""Independent targeted diagnostics after first frozen holdout. No API or external files."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from g52 import G52
def sha(n):return hashlib.sha256((ROOT/n).read_bytes()).hexdigest()
def pins():return {f:sha(f) for f in ('g52.py','reach52.py','vault52.py')}
def after_notice(path,notice,expected_review):
    n=G52()
    source='北站允许乘客进入。'
    n.publish(path,1,source)
    q=dict(question='北站开放情况？',purpose='答复')
    r=n.probe(**q)
    assert r['evidence'][0]['text']==source
    n.confirm(r['ticket'],groups=[[0]],claim='北站可进入。',reviewer='独立核查',reason='核对原件',disposition='同意')
    initial=n.probe(**q)
    assert initial['state']=='verified'
    n.publish('后续公告.md',1,notice)
    current=n.probe(**q)
    force=n.probe(**q,refresh=True)
    restored=G52.restore(n.checkpoint()).probe(**q)
    return dict(path=path,source=source,notice=notice,question=q,initial=initial,current=current,force=force,restored=restored,
                expected_review=expected_review,reopened=current['state']!='verified',survives=restored['state']=='verified')
def parallel(lines,conflict):
    n=G52()
    for j,line in enumerate(lines):n.publish(f'来源{j}.md',1,line)
    out=n.probe(question='本周东区设备运行安排是什么？',purpose='答复')
    return dict(docs=lines,requested_conflict=conflict,result=out,warning='potential-conflict' in out['issues'])
def reception():
    pins_before=pins()
    turns=[
        after_notice('现场通知.md','撤回《现场通知.md》全文。',True),
        after_notice('files/现场通知.md','撤回《files/现场通知.md》全文。',True),
        after_notice('policy.md','撤回《policy.md》全文。',True),
        after_notice('现场通知.md','撤回《旧现场通知.md》全文。',False),
        after_notice('现场通知.md','撤回《培训计划.md》全文。',False)]
    fresh=[
        parallel(['本周东区设备每日运行上限为8小时。','本周东区设备每日运行上限为6小时。'],True),
        parallel(['2026年本周东区设备每日运行上限为8小时。','2026年本周东区设备每日运行上限为6小时。'],True),
        parallel(['本周东区设备允许启用。','本周西区设备禁止启用。'],False),
        parallel(['本周东区设备允许启用。','下周东区设备禁止启用。'],False)]
    assert pins_before==pins()
    return dict(pins=pins_before,turns=turns,fresh=fresh)
if __name__=='__main__':
    result=reception()
    print(json.dumps(result,ensure_ascii=False,indent=2))

