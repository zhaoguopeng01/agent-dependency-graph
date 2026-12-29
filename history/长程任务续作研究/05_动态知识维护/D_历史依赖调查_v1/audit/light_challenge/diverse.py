"""按日期重放 3C。唯一目标名单来自 routes.csv 的 decision 列，无需标签、评分或模型。"""
import csv
import hashlib
import io
from itertools import zip_longest
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BATCH = ROOT / "results" / "batch3"
sys.path.insert(0, str(ROOT))


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise RuntimeError("此脚本只读本地归档，禁止网络连接")


sys.addaudithook(offline)
import mailrank as mr
from continue3 import series


def unique(items):
    return list(dict.fromkeys(items))


def interleave(first, second):
    """逐名次取 first_i, second_i。重复编号不补位，一侧耗尽后另一侧继续。"""
    return unique(x for pair in zip_longest(first, second) for x in pair if x is not None)


def keep_first(order, groups):
    seen = set()
    out = []
    for key in order:
        if groups[key] not in seen:
            seen.add(groups[key])
            out.append(key)
    return out


def diverse(idx, ranks):
    """先保留纯标题前二。两榜独立按规范标题保留首件，再交替、全局去重。"""
    groups = {key: mr.norm(doc["subject"]) for key, doc in idx.hist.items()}
    subjects = keep_first(ranks["Subject"], groups)
    bodies = keep_first(ranks["Text"], groups)
    return unique(ranks["Subject"][:2] + interleave(subjects, bodies))


def material(d, idx, order):
    sent, total, _ = mr.pack(d, [idx.hist[key] for key in order])
    assert all(x["ts"] < d["ts"] and x["project"] == d["project"] for x in sent)
    assert total == mr.packsize(d, sent) <= mr.PACK
    return dict(decision=d["id"], prior=" ".join(x["id"] for x in sent), tokens=total)


def persist(name, records):
    # 只写本目录。重跑校验字节一致，避免更新已冻结输入。
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    data = out.getvalue().encode("utf-8-sig")
    target = HERE / name
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError(f"{name} 与已有文件不一致，未覆盖")
    else:
        with target.open("xb") as file:
            file.write(data)
    print(name, len(records), hashlib.sha256(data).hexdigest(), flush=True)


def main():
    with (BATCH / "c" / "routes.csv").open(encoding="utf-8-sig") as f:
        targets = {r["decision"] for r in csv.DictReader(f)}
    packets = [material(d, idx, diverse(idx, ranks))
               for d, idx, ranks in mr.route(series("maven"), targets)]
    assert len(packets) == len(targets) == 44 and {r["decision"] for r in packets} == targets
    persist("diverse.csv", packets)


if __name__ == "__main__":
    main()
