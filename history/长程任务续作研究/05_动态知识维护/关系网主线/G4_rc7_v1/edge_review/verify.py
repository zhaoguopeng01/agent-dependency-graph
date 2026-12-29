"""只读检查盲审材料、位置、覆盖和版本。运行 python3 -B verify.py，只显示总数。"""
from collections import Counter
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
TASKS = (9, 13, "wrong2", "wrong3")
CLASSES = ("影响", "无影响", "关系不成立", "不确定")


def check(condition, description):
    if not condition:
        raise ValueError(description)


def load_json(file):
    return json.loads(file.read_text(encoding="utf-8"))


def project(k):
    source = load_json(BASE / "G4_rc4_v1" / "runs" / str(k) / "G.json")
    return {key: source[key] for key in ("input", "conditions")}


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def main():
    blind = load_json(BASE / "G4_rc6_v1" / "pair_check" / "blind.json")
    check(digest(blind) == "cc88d56920b5f8bf182550e77dd106c46a30c80c169ffc0439085e5a8887d0c2",
          "盲表或有向候选发生变化")
    source = {str(k): project(k) for k in TASKS}
    check(digest(source) == "58d413eee2eedd4fa645ed6ae70134f95f1813791a3646988cac7eb1aa979770",
          "指令、材料或位置发生变化")
    first, second = (source[k]["input"] for k in ("wrong2", "wrong3"))
    check(first["上一份工作稿"] == second["上一份工作稿"], "复用的旧稿不同")
    check(first["当前任务"] != second["当前任务"], "两份当期委托相同")
    check(sum(len(row["candidates"]) for row in blind.values()) == 105, "盲表对数不符")
    expected = []
    for k in TASKS:
        group = blind["wrong2" if k == "wrong3" else str(k)]
        entry = source[str(k)]
        draft = entry["input"]["上一份工作稿"]
        positions = {}
        for item in entry["conditions"]:
            pos = item["key"]
            check(pos not in positions, "旧稿位置重复")
            check(int(pos.split("@")[1]) == item["start"], "位置键与偏移不符")
            check(draft[item["start"]:item["end"]] == item["fragment"], "旧稿切片不符")
            positions[pos] = item["fragment"]
        check(positions == group["text"], "位置文本与盲表不符")
        seen = set()
        for pair in group["candidates"]:
            a, b = pair["src"], pair["dst"]
            check(a in positions and b in positions and a != b, "候选端点错误")
            check((a, b) not in seen, "有向对重复")
            seen.add((a, b))
            expected.append((k, pair["id"]))
    check(len(expected) == len(set(expected)) == 127, "任务与候选编号异常")

    rows = load_json(HERE / "labels.json")
    check(isinstance(rows, list), "需为标签数组")
    for row in rows:
        check(set(row) == {"k", "id", "label", "why"}, "字段不符")
        check(type(row["k"]) in (int, str) and row["k"] in TASKS, "任务键错误")
        check(row["label"] in CLASSES, "类别错误")
        check(isinstance(row["why"], str) and row["why"].strip(), "缺少判断理由")
    check([(r["k"], r["id"]) for r in rows] == expected, "顺序、遗漏、重复或编号错误")
    check(digest(rows) == "f41b7789c4b6683ca8a966347e41c4c36b14ba649e09a22921d6e18d5e1f110d",
          "标签或理由与盲审版本不同")
    check(hashlib.sha256((HERE / "rubric.md").read_bytes()).hexdigest() ==
          "ec4d542d795102abf902a8f6dc57acd40194b35daf0dd6027ed17220152ebe6e",
          "判据与盲审版本不同")
    counts = Counter(row["label"] for row in rows)
    print("旧位置对 105，任务判断", len(rows), "，".join(f"{c} {counts[c]}" for c in CLASSES))


if __name__ == "__main__":
    main()
