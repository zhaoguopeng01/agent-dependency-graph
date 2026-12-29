from pathlib import Path
import sys
import tempfile
import json
sys.path.insert(0,str(Path.cwd()))
import probe55 as p
sys.path.insert(0,str(p.BASE/'G5_5_v1'))
from g55 import G55
base = Path(tempfile.mkdtemp(dir=p.HERE,prefix='diagnostic-'))
report = []
for variant in ('exact','stable','fresh'):
    root = base/variant
    root.mkdir(mode=0o700)
    g = G55(root)
    add, gone, stable = 'inputs/notice.md','inputs/legacy.md','inputs/calendar.md'
    fixed = {stable:'季度图录。'} if variant=='stable' else {}
    g.publish(1,{p.A:p.stock(3),gone:'例行闭馆通知。',**fixed},p.TASK)
    if variant=='stable':
        g.read(stable)
    if variant!='fresh':
        g.write(p.V,'按季更新图录。',uses=[])
    g.read(p.A)
    g.write(p.W,'登记三件。\n临展柜不外借。',uses=[p.use(p.A)])
    seal = g.end_stage()
    g.close()
    g = G55.resume(root,seal)
    g.publish(2,{p.A:p.stock(4),add:'补充公告\n'+'新增区域清单。'*650,**fixed},p.TASK)
    if variant=='fresh':
        g.write(p.V,'按季更新图录。',uses=[])
    plan = g.prepare_review(p.P,since=1)
    report.append(dict(variant=variant,review=g.review(),index=plan['index'],draft=g.inspect(p.V)))
    print(variant,report[-1]['review'],plan['index'])
    g.end_stage()
    g.close()
(base/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(base.name)

