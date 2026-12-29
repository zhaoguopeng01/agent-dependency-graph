"""只读核对 v1 登记、设计稿和既有档案。不导入实验代码。"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COURSE = ROOT.parent.parent


def source(name, base=ROOT):
    file = (base / name).resolve()
    if not file.is_file() or COURSE not in file.parents:
        raise ValueError(f"课题内未找到文件 {file}")
    return file


def read(name):
    return json.loads(source(name).read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, label):
    if not ok:
        raise ValueError(f"登记核对未通过 {label}")


def verify():
    index = read("登记快照_v1.json")
    q = [s[2:] for s in source("../../README.md").read_text().splitlines()
         if s.startswith("> ")]
    check(len(q) == 1 and sha(q[0].encode()) == index["问题原文sha256"]
          == read("../A_维护核验/范围锁定.json")["question_sha256"], "立项原文")
    for key in ["原记录sha256", "设计稿sha256"]:
        for name, digest in index[key].items():
            check(sha(source(name).read_bytes()) == digest, name)
    ledger = source("版本台账.md").read_text()
    for code, row in index["主线登记"].items():
        check(f"| {code} |" in ledger, code)
        for item in row["来源"]:
            check(item in index["原记录sha256"] or item in index["设计稿sha256"], item)
    for code in index["局部标签"]:
        check(f"| {code} |" in ledger, code)

    count = 0
    for name, seal in index["历史封存清单"].items():
        path = source(name)
        check(sha(path.read_bytes()) == seal["sha256"], name)
        lines = path.read_text().splitlines()
        check(len(lines) == seal["条数"], name)
        for line in lines:
            digest, filename = line.split("  ", 1)
            target = source(filename, path.parent)
            check(sha(target.read_bytes()) == digest, target)
            count += 1
    check(count == index["历史封存条数"], "封存条数")
    print(f"旧档案 {len(index['历史封存清单'])} 份清单，{count} 条记录全部一致")

    family = index["Django状态继承"]
    parent = source(family["T2"])
    data = read(parent)["state"]
    # 旧 g.fmt 保留 JSON 原键顺序。
    state_hash = sha(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    check(state_hash == family["状态sha256"], "T2 状态")
    check(len(data["events"]) == 2, "T2 事件")
    for branch, name in family["T3"].items():
        result = read(name)
        check(result["parent"] == sha(parent.read_bytes())
              and result["prev_hash"] == state_hash, branch)
        check(len(result["state"]["events"]) == 3, branch)
        for key in ["events", "archive"]:
            check(result["state"][key][:len(data[key])] == data[key], f"{branch} {key}")
    print(f"同一 T2 父本核对通过，{len(family['T3'])} 份 T3 回执的档案及事件前缀一致")

    docs = ["../../README.md", "../分阶段研究约定.md", "../阶段进度.md",
            "版本台账.md", *index["设计稿sha256"]]
    links = 0
    for doc in docs:
        p = source(doc)
        for ref in re.findall(r"\]\(([^)\n]+)\)", p.read_text()):
            if ref.startswith(("http://", "https://", "#")):
                continue
            name, _, fragment = ref.partition("#")
            target = (p.parent / name).resolve()
            check(target.exists() and COURSE in target.parents, f"{doc} -> {ref}")
            if re.fullmatch(r"L\d+", fragment):
                check(int(fragment[1:]) <= len(target.read_text().splitlines()), ref)
            links += 1
    print(f"立项原文、版本标签、{len(index['原记录sha256'])} 份来源、"
          f"{len(index['设计稿sha256'])} 份设计文件、{links} 个本地链接核对通过")
    print("只核对记录与文件一致性，未执行方法、模型调用或结果复判。")


if __name__ == "__main__":
    verify()
