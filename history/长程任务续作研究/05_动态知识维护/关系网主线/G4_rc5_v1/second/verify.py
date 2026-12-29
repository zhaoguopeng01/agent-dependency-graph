"""用 python3 -B verify.py 复核独立判读的范围、顺序及逐批锁定摘要。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "G4_rc4_v1"))
from base4 import o, read

# 本批连同所有先前批次的有序记录，按 JSON 规范化后取摘要。
LOCKS = (
    (2, 6, "9d2506a5864c823a279425b14cc0ee3eb55ba8253f2117ded742753096d2002c"),
    (3, 12, "e1246e272cfb2d0b93c913e1fbeec2cb0743440f41a7bbd7599944c70f52a6a9"),
    (8, 25, "354bc730d221a5b60328b24b265e3a05ad87308274322377a86b9908056a8291"),
    (11, 32, "85647b812477f71d29197c3613a10d98708ade34afe7b8eef8441bc35623c1c7"),
    (12, 42, "c7deba53e4e56754c03d0b8495a0ca8d42439f6d623c4b6a942ce2d1bfc200fb"),
    (9, 65, "7f9afe7144328e28f385dc3d3cfa61575d12f0293186856e95b232c89089b1d7"),
    (13, 87, "6be47cfe99778068c41d2db978520c29e3fc53aaf21e5b87495b237e698b2908"),
)
LABELS = ("应复查", "稳定可沿用", "脱离本期", "不确定")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def main():
    rows = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
    require(isinstance(rows, list) and len(rows) == 87, "应有 87 项独立判断")
    start = 0
    for k, end, locked in LOCKS:
        src = read(o.spot(k, "G") / "maintain" / "request.json")
        payload = src["messages"][0]["content"].split(o.MNT + "\n", 1)[1]
        keys = [c["事项"] for c in json.loads(payload)["前次有定位的条件仅供复查"]]
        require(len(keys) == len(set(keys)) == end - start, f"{k} 旧键范围变化")
        for key, row in zip(keys, rows[start:end]):
            require(set(row) == {"k", "key", "label", "why"}, f"{k} 字段异常")
            require(type(row["k"]) is int and row["k"] == k and row["key"] == key,
                    f"{k} 旧键或次序不符")
            require(row["label"] in LABELS and isinstance(row["why"], str)
                    and bool(row["why"].strip()), f"{k} 分类或依据缺失")
        data = json.dumps(rows[:end], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        require(sha256(data.encode("utf-8")).hexdigest() == locked, f"{k} 锁定内容变化")
        start = end
    counts = Counter(r["label"] for r in rows)
    print(f"{len(LOCKS)} 批 {len(rows)} 项全部通过", {label: counts[label] for label in LABELS})


if __name__ == "__main__":
    main()
