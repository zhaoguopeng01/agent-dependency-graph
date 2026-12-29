"""One-time immutable record. Run only after the full read-only precheck."""
from blind import *
def main():
    q=read(ROOT/'usage_totals.json')
    raw=read(ROOT/'outcomes.json')
    r=raw['strict']
    index=ROOT/'SHA256SUMS'
    assert not index.exists() and not (G/'登记快照_v4.json').exists()
    seals=''.join(digest(f)+'  '+str(f.relative_to(ROOT))+'\n' for f in sorted(ROOT.rglob('*'))
        if f.is_file() and f!=index and f.name!='.DS_Store' and '__pycache__' not in f.parts)
    with index.open('x') as f:f.write(seals)
    pins=[G/'登记快照_v3.json',T/'SHA256SUMS',H/'SHA256SUMS',H/'core.py']
    pins.extend(ROOT/y for y in ('lock.json','scope.py','claims.py','run.py','bounded.py','repair.py','current.py',
                     'fork.py','outcomes.json','usage_totals.json','metrics.json','SHA256SUMS','00_阶段把关.md','verify.py'))
    note=dict(日期='2026-12-20',上一登记='登记快照_v3.json',开发候选='G4-rc3',方法父本='G4-rc2',
        兼容父本='G3.3-U',默认版本变更=False,本次范围='仅开发旧档。九条路径，八个情景，十五个任务时点。两支共用一次首期。',
        修订={'G4-rc2.r1':'T01字段范围表达，离线','G4-rc3':'开放文本主试，复用同一 Network AB',
         'G4-rc3.r1':'局部定义原文定位，可选，诊断','G4-rc3.r2':'有界维护提示，独立修订分支','G4-rc3.r3':'按期引用视图，离线'},
        模型='gpt-6.2-sol medium',试验内独立会话=q['threads'],试验内词元=q['total_tokens'],
        主试通过时点={a:len(v) for a,v in r['passed'].items()},整条通过={a:len(v) for a,v in r['complete'].items()},
        超限未送写=list(raw['compact']),单列修订=raw['compact'],未启动=['Qwen','新项目','正式论文集','综合候选切换'],
        核对={str(p.relative_to(G)):digest(p) for p in pins})
    with (G/'登记快照_v4.json').open('x') as f:json.dump(note,f,ensure_ascii=False,indent=2);f.write('\n')
    print('files',len(seals.splitlines()),digest(index))
if __name__=='__main__':main()
