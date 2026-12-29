"""只核对冻结的旧稿投影、原始片段和本目录中的标注。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUNS = BASE.parents[1] / "G4_rc4_v1" / "runs"
DIGESTS = {
    9: "29091e4f51ec03d2fa3fc6d8d181cdb110ddc25cd3782b8eda38404afb4a2002",
    13: "b662ccdf9dd405315836786b0181858f91af070f1004fc4b9865c855bb23fcfc",
    "wrong2": "fe60c8d58012147ed2ea5fd82577e3597378e033e0980a7e1995aa7f981327a8",
}
EDGE_HASH = "7c344d88aaff1d1fffe9737da5ed3c865c1913aa02d6f1a51d10626a48b9e5df"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def fragments(k):
    raw = json.loads((RUNS / str(k) / "G.json").read_text(encoding="utf-8"))
    old = raw["input"]["上一份工作稿"]
    cs = raw["conditions"] if "conditions" in raw else raw["input"]["conditions"]
    projected = json.dumps([old, cs], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    check(sha256(projected.encode()).hexdigest() == DIGESTS[k], f"{k} 输入投影已变")
    index = {}
    for c in cs:
        key, start, end = c["key"], c["start"], c["end"]
        check(key not in index and key.endswith(f"@{start}"), f"{k} 片段标识异常 {key}")
        check(0 <= start < end <= len(old) and old[start:end] == c["fragment"], f"{k} 切片错误 {key}")
        index[key] = c["fragment"]
    return index


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", choices=[str(k) for k in DIGESTS])
    args = parser.parse_args()
    originals = {k: fragments(k) for k in DIGESTS}
    raw = (BASE / "edges.json").read_bytes()
    rows = json.loads(raw)
    check(type(rows) is list, "须为数组")
    seen = set()
    for i, row in enumerate(rows, 1):
        check(type(row) is dict and set(row) == {"k", "src", "dst", "type", "why", "certain"}, f"{i} 字段异常")
        k, src, dst = row["k"], row["src"], row["dst"]
        check(type(k) in (str, int) and k in originals, f"{i} 稿件异常")
        check(type(row["certain"]) is bool, f"{i} 置信标志异常")
        for field in ("type", "why", "src", "dst"):
            check(type(row[field]) is str and row[field].strip(), f"{i} 空白或非字符串 {field}")
        check(src != dst and src in originals[k] and dst in originals[k], f"{i} 端点异常")
        check((k, src, dst) not in seen, f"{i} 有向对重复")
        seen.add((k, src, dst))
        if args.review == str(k):
            print(i, src, "→", dst, row["type"], "确定" if row["certain"] else "存疑")
            print(originals[k][src], originals[k][dst], row["why"], sep="\n")
    check({e[0] for e in seen} == set(DIGESTS), "缺少稿件")
    check(sha256(raw).hexdigest() == EDGE_HASH, "标注文件已变")
    print(f"复核通过，共 {len(seen)} 条。")


if __name__ == "__main__":
    main()
