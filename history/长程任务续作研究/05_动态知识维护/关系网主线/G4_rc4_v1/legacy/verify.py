"""Offline consistency check. No application imports, generated answers or model calls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent.parent / "G4_纠偏_v1"
SEAL = "899f5230bc0dfd0cdb6d975a16903493491ea4e13fd06cb733d15ea17f2122aa"
RUBRIC = "60a4f969f0c2c0cf9198cd1d6bffb6d13fdce1edb29c6a4b81f2e3b1f5d5ee1d"
# Digest of the pretty-printed JSON array through each time point, including final LF.
PREFIXES = {
    2: "c53108f63258a6bf49e20bcac63d69e0842d1713724143b597d042987063cc17",
    3: "934b8965557221b74341e77d65c4adb51dc86bc245154c018c2218b21186c62e",
    8: "0f079d69a8644ce6c9dcae6946f1e1acd535c0c5febc0fecf2e3600bbaf65a35",
    11: "8ab67a27f4dcfdea9e050e42e6bd931f634487b6776e30cf753568e5ce2bac5e",
    12: "2766a0fd305f20f9522acd0c6d27355cc0389a541f8f445aab19bc55c572d63a",
}
LABELS = ("应复查", "稳定可沿用", "脱离本期", "不确定")
# Number of old keys, current time, original documents, first new document.
STEPS = {
    2: (6, "第2期", ["A", "B", "C", "D", "H"], "D"),
    3: (6, "第2期", ["A", "B", "C", "D", "H"], "D"),
    8: (13, "R2", [f"R1.{i}" for i in range(1, 8)] + [f"R2.{i}" for i in range(1, 7)], "R2.1"),
    11: (7, "2025-06-12T18:45:22Z", ["M144789", "M144791", "M144797", "M144802"], "M144791"),
    12: (10, "2025-06-14T08:32:55Z", ["M144789", "M144791", "M144797", "M144802", "M144810"], "M144810"),
}


def check(value, message):
    if not value:
        raise ValueError(message)


def checked_bytes(path, fingerprint):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == fingerprint, f"SHA-256 mismatch for {path}")
    return data


def inputs():
    manifest = checked_bytes(OLD / "SHA256SUMS", SEAL).decode().splitlines()
    hashes = {}
    for line in manifest:
        digest, name = line.split("  ", 1)
        check(name not in hashes, f"duplicate manifest entry {name}")
        hashes[name] = digest

    def sealed_json(name):
        return json.loads(checked_bytes(OLD / name, hashes[name]))

    raw = sealed_json("candidates.json")
    flagged = {int(k): r["flagged"] for k, r in raw.items() if r.get("flagged")}
    check(flagged.keys() == STEPS.keys(), "unexpected set of flagged times")
    records = {}
    for k, (n, at, docs, first) in STEPS.items():
        request = sealed_json(f"batches/{k:02d}/G/maintain/request.json")
        (msg,) = request["messages"]
        check(msg["role"] == "user", f"k={k} unexpected role")
        content = msg["content"]
        record = json.loads(content[content.index("{"):])
        check(set(record) == {"本次材料", "前次有定位的条件仅供复查"}, f"k={k} request fields")
        visible = record["本次材料"]
        old = record["前次有定位的条件仅供复查"]
        originals = visible["截至当前的原件"]
        check(visible["当前时点"] == at, f"k={k} time")
        check([d["id"] for d in originals] == docs, f"k={k} available documents")
        check(visible["本期新增"] == docs[docs.index(first):], f"k={k} new documents")
        check(n == len(old) == len(flagged[k]) == len(set(flagged[k])), f"k={k} count")
        check({r["事项"] for r in old} == set(flagged[k]), f"k={k} prior vs flagged")
        sources = {d["id"]: d["text"] for d in originals}
        sources["RULE"] = visible["共同委托"]
        sources["TASK"] = visible["当前任务"]
        sources["PREV"] = visible["上一份工作稿"]
        for i, task in enumerate(visible["历次旧委托"], 1):
            sources[f"TASK.{i}"] = task["任务"]
        for item in old:
            check(item["依据"] and item["适用范围"] and item["仅指此条件"] and item["状态"],
                  f"k={k} prior content")
            for ref in item["依据"]:
                source = ref["id"]
                check(source not in visible["本期新增"] + ["TASK", "PREV"], f"k={k} premise time")
                check(ref["quote"] and sources[source][ref["start"]:ref["end"]] == ref["quote"],
                      f"k={k} prior quote in {source}")
        records[k] = (old, sources)
    check(records[2][0] == records[3][0], "different old keys for common first delivery")
    for name in ["A", "B", "C", "RULE", "TASK.1", "PREV"]:
        check(records[2][1][name] == records[3][1][name], f"shared first delivery {name}")
    for name in STEPS[11][2] + ["RULE", "TASK.1"]:
        check(records[11][1][name] == records[12][1][name], f"M1 history {name}")
    check(records[11][1]["TASK"] == records[12][1]["TASK.2"], "M1 prior task")
    return flagged, records


def verify():
    checked_bytes(HERE / "rubric.md", RUBRIC)
    rows = json.loads(checked_bytes(HERE / "labels.json", PREFIXES[12]))
    flagged, records = inputs()
    expected = [(k, key) for k in STEPS for key in flagged[k]]
    check(len(rows) == len(set(expected)) == 42, "total number of old triggers")
    check([(r["k"], r["key"]) for r in rows] == expected, "not an exact ordered cover")
    for k, pin in PREFIXES.items():
        part = [r for r in rows if r["k"] <= k]
        data = (json.dumps(part, ensure_ascii=False, indent=2) + "\n").encode()
        check(sha256(data).hexdigest() == pin, f"k={k} prefix changed")
    for r in rows:
        identity = (r["k"], r["key"])
        src = records[r["k"]][1]
        check(r["label"] in LABELS and r["why"].strip(), f"{identity} judgment")
        check([e["source"] for e in r["evidence"]] == r["sources"], f"{identity} references")
        check(set(r["sources"]) - {"PREV"}, f"{identity} no independent reference")
        for e in r["evidence"]:
            check(e["quote"].strip() and e["quote"] in src[e["source"]], f"{identity} quote")
    counts = Counter(r["label"] for r in rows)
    return {
        "sealed_requests": len(records),
        "flagged_pairs": len(rows),
        "old_quote_offsets": sum(len(r["依据"]) for old, _ in records.values() for r in old),
        "review_quotes": sum(len(r["evidence"]) for r in rows),
        "labels": {label: counts[label] for label in LABELS},
        "conservative_keep": counts["应复查"] + counts["不确定"],
        "labels_sha256": PREFIXES[12],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
