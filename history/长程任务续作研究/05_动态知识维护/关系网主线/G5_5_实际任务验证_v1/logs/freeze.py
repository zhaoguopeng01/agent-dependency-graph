"""Seal only this validation after human-readable results and independent review exist."""
import hashlib,json
from pathlib import Path
b=Path(__file__).resolve().parents[1]
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def ref(f):return str(f.relative_to(b.parent))
ledger=b.parent/'登记快照_v30.json'
previous=b.parent/'登记快照_v29.json'
assert not ledger.exists() and digest(previous)=='5862df52f5020e028669f4b91a34a040fd5bbca06b52d2f1d3a4e74aaa0fe4cc'
files=[previous,b.parent/'版本台账_G5.5_实际任务验证.md',b/'00_把关摘要.md',b/'复核入口.md',b/'supervision/08_独立终审.md',b/'task/lock.json',b/'logs/verify.py',b/'logs/cost-live-6.json',b/'logs/计量与判读.md',b/'logs/final_replay.txt',b/'logs/comparison6.json',b/'run/live/G/6/seal.json']
assert all(p.exists() for p in files)
assert 'PASS 15' in (b/'logs/final_replay.txt').read_text()
assert not any(p.is_symlink() for p in b.rglob('*'))
assert not list(b.rglob('*.tmp')) and not list((b/'supervision').glob('tmp*'))
paths=sorted(p for p in b.rglob('*') if p.is_file())
manifest=b/'SHA256SUMS'
with manifest.open('x') as f:
 for p in paths:f.write(digest(p)+'  '+str(p.relative_to(b))+'\n')
files.append(manifest)
result={'上一登记':previous.name,'版本':'G5.5 冻结版，实际任务验证 v1','封存条数':len(paths),'冻结核心变更':0,'参试角色':22,'额外接入预检角色':4,'外部付费 API 调用':0,'项目数':1,'期数':6,'答卷数':12,'G交付':6,'R交付':6,'重做答卷':0,'状态':'本轮交付均通过，未显示相对优势。后续待把关。','核对':{ref(p):digest(p) for p in files}}
with ledger.open('x') as f:json.dump(result,f,indent=1,ensure_ascii=False)
print(len(paths),digest(manifest),digest(ledger))
