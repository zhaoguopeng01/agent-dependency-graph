"""离线复查 LVK 手工参考表。默认只读，传入 --trace 可查看逐件依据。"""
import argparse
import csv
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "asof.json"
DIGEST = "d372c906e21eb0a77c59b6494e49a755da49646aad016fbd29c9a097f6401fa9"
HEADER = "period,event,action,authority,map,area,kind,kindref,external".split(",")
CUTS = "05-01 05-16 06-01 06-16 07-01 07-16 08-01".split()
CUTS = [datetime.fromisoformat("2024-" + s + "T00:00:00+00:00") for s in CUTS]
TEAM = "The LIGO Scientific Collaboration, the Virgo Collaboration, and the KAGRA Collaboration report:"
EVENT = re.compile(r"\b[Ss]([0-9]{6})([A-Za-z]+)\b")
AREA = re.compile(r"For the (\S+) sky map, the 90% credible region is (?:well fit by an ellipse with an area of )?([0-9]+) deg2")
CLASS = re.compile(r"classification of the (?:GW signal|candidate), in order of descending probability, is ([A-Za-z]+) \(([^)]+)\)")
# 这两份是编目交叉匹配，未报告后援观测。其余非 LVK 题名已逐件核对。
CATALOGS = {"36235", "36243"}


def events(s):
    return {"S" + date + suffix.lower() for date, suffix in EVENT.findall(s)}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def adjudicate(event, records, trace):
    action, authority, sky, area, kind, kindref, external = ["CHECK"] + ["-"] * 6
    for t, item, body, title_ids, body_ids in records:
        cid = item["id"]
        if event not in title_ids and event not in body_ids:
            continue
        if TEAM not in body:
            if event in title_ids and cid not in CATALOGS:
                external = cid
            continue
        require(event in body_ids and event in title_ids, (cid, event, "正式原件编号冲突"))
        steps = []
        if f"The trigger {event} is no longer considered to be a candidate of interest." in body:
            action, authority = "DROP", cid
            sky = area = kind = kindref = "-"
            steps.append("DROP")
        elif "now find this event as a low-significance candidate" in body:
            action, authority = "LOW", cid
            steps.append("LOW")
        elif f"We identified the compact binary merger candidate {event} during" in body:
            require(action == "CHECK", (cid, event, "重复初始认定"))
            action, authority = "KEEP", cid
            steps.append("KEEP")
        else:
            require(re.search(r"We have conducted further (?:offline )?analysis", body) and action == "KEEP",
                    (cid, event, "需单独复查的更新"))
        maps, classes = AREA.findall(body), CLASS.findall(body)
        require(len(maps) == body.count("90% credible region") <= 1, (cid, "面积解析不完整"))
        require(len(classes) == body.count("descending probability") <= 1, (cid, "分类解析不完整"))
        if maps:
            (name, area), = maps
            sky = cid
            steps.append(f"{name} {area} deg2")
        if classes:
            (kind, probability), = classes
            kindref = cid
            steps.append(f"{kind} ({probability})")
        require(steps, (cid, event, "未识别的正式分析"))
        if trace:
            print(" ", t.date(), cid, " | ".join(steps))
    if trace:
        print("  最近外部观测", external)
    return [action, authority, sky, area, kind, kindref, external]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", action="store_true")
    opts = parser.parse_args()
    raw = DATA.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DIGEST, "数据有变动，需重新审阅原文")
    archive = []
    for item in json.loads(raw):
        utc = datetime.fromisoformat(item["utc"].replace("Z", "+00:00"))
        body = " ".join(item["body"].split())
        archive.append((utc, item, body, events(item["title"]), events(body)))
    archive.sort(key=lambda r: r[0])
    require(len({r[1]["id"] for r in archive}) == len(archive), "重复通报号")
    rebuilt = {}
    for period, (left, right) in enumerate(zip(CUTS, CUTS[1:]), 1):
        visible = [r for r in archive if r[0] < right]
        new = [r for r in visible if left <= r[0] and r[3]]
        objects = sorted({event for r in new for event in r[3]})
        status = Counter()
        for event in objects:
            if opts.trace:
                print(period, event)
            fields = adjudicate(event, visible, opts.trace)
            rebuilt[(str(period), event)] = fields
            status[fields[0]] += 1
        print(period, "题名通报", len(new), "事件", len(objects), dict(status))
    with (HERE / "gold.csv").open(encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        require(next(rows) == HEADER, "列名或顺序有误")
        hand = {}
        for p, event, *fields in rows:
            require((p, event) not in hand, (p, event, "重复行"))
            hand[(p, event)] = fields
    mismatch = [(key, hand.get(key), rebuilt.get(key)) for key in sorted(hand.keys() | rebuilt.keys())
                if hand.get(key) != rebuilt.get(key)]
    require(not mismatch, ("键、人工值、原文复算值", mismatch))
    print("通过", len(rebuilt), "行", len({e for _, e in rebuilt}), "个唯一事件",
          dict(Counter(row[0] for row in rebuilt.values())), "有外部观测", sum(row[-1] != "-" for row in rebuilt.values()))


if __name__ == "__main__":
    main()
