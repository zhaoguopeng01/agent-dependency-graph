"""Verify the final, local evidence inventory. Never reads outside this batch."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json,sys,argparse
BASE=Path(__file__).resolve().parents[1]
DEST=BASE/"证据清单.json"
def files():
    for f in sorted(BASE.rglob('*')):
        if f==DEST or f.name in (".DS_Store",".live-b2.lock") or "__pycache__" in f.parts:continue
        if f.is_symlink():raise ValueError(f)
        if f.is_file():yield f
def sign(f):
    digest=sha256()
    with f.open("rb") as stream:
        for data in iter(lambda:stream.read(2**20),b""):digest.update(data)
    return dict(bytes=f.stat().st_size,sha256=digest.hexdigest())
def payload():
    known={str(f.relative_to(BASE)):sign(f) for f in files()}
    size=Counter()
    for part,d in known.items():size[part.split('/')[0] if "/" in part else 'root']+=d["bytes"]
    return dict(note="本地文件核对清单。保留所有运行和核查文件，忽略本清单、macOS 目录元数据、Python 缓存和单实例锁。无需模型调用，不具外部时间戳证明效力。",
        files=len(known),bytes=sum(size.values()),bytes_by_folder=size,entries=known)
def verify():
    obj=json.loads(DEST.read_bytes())
    current=payload()
    a,b=obj["entries"],current["entries"]
    errors=[k for k in sorted(a) if a[k]!=b.get(k)]
    if errors:raise ValueError(("文件缺失或变化",len(errors),errors[:6]))
    if obj["files"]!=len(a) or obj['bytes']!=sum(x["bytes"] for x in a.values()):raise ValueError("统计量不匹配")
    if len(b)>len(a):print("另有清单后新增文件",len(b)-len(a))
    print("核对通过",len(a),"文件",obj["bytes"],"字节",sign(DEST)["sha256"])
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--create",action="store_true")
    args=ap.parse_args()
    if args.create:
        if not (BASE/"qc"/"P3-2.accepted.json").is_file():raise ValueError("仅在整批签收后归档")
        obj=payload()
        with DEST.open("x",encoding="utf8") as f:f.write(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=1)+"\n")
    verify()
