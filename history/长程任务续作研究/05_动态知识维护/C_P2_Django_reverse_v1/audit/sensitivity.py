"""Independent, offline retrieval checks. Reads the three inputs and two G3 parents only."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TARGET = HERE / "sensitivity.json"
HEADER = re.compile(r"^L(\d+)-(\d+)\n", re.MULTILINE)


def check(ok, error):
    if not ok:
        raise ValueError(error)


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def parts(doc, raw):
    """Recover original bytes per range. Do not treat the D headers as content."""
    lines = raw["text"].splitlines(keepends=True)
    if doc["id"] == raw["id"]:
        return [(1, len(lines), raw["text"])]
    view = doc["text"]
    marks = list(HEADER.finditer(view))
    check(marks and marks[0].start() == 0, doc["id"])
    out = []
    for j, mark in enumerate(marks):
        a, b = map(int, mark.groups())
        check(1 <= a <= b <= len(lines), (doc["id"], a, b))
        body = "".join(lines[a-1:b])
        end = marks[j+1].start() if j+1 < len(marks) else len(view)
        actual = view[mark.end():end]
        check(actual == body or (end < len(view) and actual == body + "\n"),
              ("mismatched source range", doc["id"], a, b))
        out.append((a, b, body))
    return out


def hits(body, candidates, blocks):
    """Find exact full lines within one source block. Report original line numbers."""
    found = []
    for uid in sorted(candidates):
        for a, _, text in blocks[uid]:
            pos = text.find(body)
            while pos >= 0:
                end = pos + len(body)
                if (not pos or text[pos-1] == "\n") and (end == len(text) or body.endswith("\n")):
                    first = a + text.count("\n", 0, pos)
                    found.append([uid, first, first + len(body.splitlines()) - 1])
                pos = text.find(body, pos + 1)
    return found


def refs(row):
    return set(row["policy"] + row["context"] + sum(row["evidence"], []))


def compare(n, state, boxes, by_path, meta, texts, blocks):
    events = state["events"]
    rows = {(event["period"], r["key"]): refs(r) for event in events for r in event["items"]}
    check(len(rows) == sum(len(e["items"]) for e in events), "duplicate key within period")
    history = set().union(*rows.values())
    u = set().union(*(v for (t, _), v in rows.items() if t == n-1))
    d = {doc["id"] for doc in boxes[n]["docs"]}
    prev, curr = by_path[n-1], by_path[n]
    common = curr.keys() & prev.keys()
    changed = {p for p in common if texts[prev[p]] != texts[curr[p]]}
    loc = {i: meta[i]["loc"] for i in meta}
    seed = {i for i in history if loc[i] in changed}
    detail = {}
    for uid in sorted(history):
        p = loc[uid]
        segments = []
        for a, b, body in blocks[uid]:
            segments.append(dict(
                lines=[a, b], sha256=digest(body),
                F=hits(body, [curr[p]] if p in curr else [], blocks),
                D=hits(body, {i for i in d if loc[i] == p}, blocks),
                U=hits(body, {i for i in u if loc[i] == p}, blocks),
            ))
        detail[uid] = dict(path=p, source=meta[uid]["src"], date=meta[uid]["date"],
                           version=meta[uid]["tag"], in_U=uid in u,
                           path_changed=p in changed, blocks=segments)

    def coverage(ids):
        result = dict(records=len(ids), blocks=sum(len(detail[i]["blocks"]) for i in ids))
        for label in ("F", "D", "U", "DU"):
            missing = {}
            for i in sorted(ids):
                left = [s["lines"] for s in detail[i]["blocks"] if not any(s[k] for k in label)]
                if left:
                    missing[i] = left
            result[label] = dict(full_records=len(ids)-len(missing),
                                 matched_blocks=result["blocks"]-sum(map(len, missing.values())),
                                 missing=missing)
        return result

    def expand(seeds):
        # One hop. L is restricted to a single (period, key); G shares keys across periods.
        direct = {r for r, ids in rows.items() if ids & seeds}
        keys = {k for t, k in direct}
        linked = {r for r in rows if r[1] in keys}
        p = u | seeds
        local = u.union(*(rows[r] for r in direct))
        graph = u.union(*(rows[r] for r in linked))
        check(u <= p <= local <= graph <= history, "retrieval nesting")
        return dict(seeds=sorted(seeds), direct_rows=sorted(direct), cross_period_rows=sorted(linked-direct),
                    counts=dict(U=len(u), P=len(p), L=len(local), G=len(graph), H=len(history)),
                    P_minus_U=sorted(p-u), L_minus_P=sorted(local-p), G_minus_L=sorted(graph-local),
                    G_minus_P=sorted(graph-p), G_minus_U=sorted(graph-u), H_minus_G=sorted(history-graph))

    def scenario(seeds):
        full = expand(seeds)
        tests = {}
        for path in sorted(changed):
            picked = {i for i in seeds if loc[i] == path}
            single, omit = expand(picked), expand(seeds-picked)
            for key in ("P_minus_U", "G_minus_U"):
                check(set(full[key]) == set(single[key]) | set(omit[key]), "one-hop union")
            tests[path] = dict(alone=single, omitted=omit)
        return dict(all_paths=full, by_path=tests,
                    coverage={k: coverage(full[k]) for k in ("seeds", "P_minus_U", "G_minus_P", "G_minus_U", "G_minus_L")})

    # Keep the same changed paths, but test only the specific historical records
    # with at least one missing block, without expanding to their sibling excerpts.
    block_seed = {i for i in seed if any(not b["F"] for b in detail[i]["blocks"])}
    paths = {p: dict(before=prev[p], after=curr[p], before_sha256=digest(texts[prev[p]]),
                     after_sha256=digest(texts[curr[p]])) for p in sorted(changed)}
    return dict(cutoff=boxes[n]["date"], common_paths=len(common), changed=paths,
                new_paths=sorted(curr.keys()-prev.keys()), missing_paths=sorted(prev.keys()-curr.keys()),
                U=sorted(u), D=sorted(d), H=sorted(history), history_detail=detail,
                whole_file=scenario(seed), missing_block=scenario(block_seed))


def run():
    hashes = {}

    def read(name):
        data = (ROOT / name).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        return json.loads(data)

    boxes, by_path, meta, texts, blocks, states = {}, {}, {}, {}, {}, {}
    archive, prefix = [], []
    for t in (1, 2, 3):
        folder = "C_P2_Django_v1" if t <= 2 else "C_P2_Django_T3_v1"
        box = boxes[t] = read(f"{folder}/inputs/T{t}.json")
        raw = {doc["id"]: doc for doc in box["raw"]}
        paths = by_path[t] = {box["meta"][i]["loc"]: i for i in raw}
        check(len(paths) == len(box["raw"]), "duplicate path")
        for doc in box["raw"] + box["docs"]:
            uid = doc["id"]
            record = box["meta"][uid]
            source = raw[record["src"]]
            check(uid not in texts and source["id"] == paths[record["loc"]], "invalid origin")
            check(doc["file"].split("#")[0] == source["file"] == record["tag"] + "/" + record["loc"],
                  "file metadata mismatch")
            meta[uid], texts[uid], blocks[uid] = record, doc["text"], parts(doc, source)
            archive.append(doc)
        if t == 3:
            continue
        result = read(f"C_P2_Django_feedback_v2/runs/T{t}/G3/result.json")
        state = states[t] = result["state"]
        check(result["stage"] == t and result["method"] == "G3" and not result["issue"], "parent")
        check(state["archive"] == archive and state["events"][:-1] == prefix, "prefix mismatch")
        check(not state["unknown"] and not state["fallback"] and not state["hold"], "parent incomplete")
        prefix = state["events"]
        event = prefix[-1]
        check(event["period"] == t and event["arrivals"] == [v["id"] for v in box["docs"]], "period")
        check(all(refs(item) <= texts.keys() for item in event["items"]), "future reference")
    output = dict(
        hashes=hashes,
        definitions=dict(
            U="上期全部引用", H="历史引用并集", D="本期输入摘录", F="本期同路径原件全文",
            DU="同路径本期 D 或旧 U 的单个原文块中，完整逐行重现。各段可由不同来源提供。",
            matches="每条命中依次记录材料编号、原件起行和止行。保留原始行尾，不拼接多段，不跨路径。",
            whole_file="相邻快照同路径原文改变，命中各期该路径全部历史引用。",
            missing_block="限整件触发范围，旧引用至少一个原文块未在新全文重现时才触发该条引用。",
            P="U 加触发引用", L="U 加各期被直接命中的单条事项的全部共引，禁用跨期同号连接。",
            G="U 加各期被命中事项代号对应的全部引用。只展开一轮。",
            limits="仅检验预取。正文重现不代表同版、等效、适用或被使用，段落缺失也不代表行动变化。",
        ),
    )
    for n in (2, 3):
        output[f"T{n}"] = compare(n, states[n-1], boxes, by_path, meta, texts, blocks)
    check(output["T2"]["U"] == sorted(states[2]["prefetch"]), "T2 prefetch")
    return output


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Create once. Default verifies byte-for-byte.")
    args = parser.parse_args()
    data = run()
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    if args.build:
        with TARGET.open("xb") as handle:
            handle.write(encoded)
    check(TARGET.read_bytes() == encoded, "sensitivity.json differs from recomputation")
    for stage in ("T2", "T3"):
        report = data[stage]
        print(stage, len(report["changed"]), "of", report["common_paths"], "shared paths changed")
        for method in ("whole_file", "missing_block"):
            item = report[method]
            print(method, item["all_paths"]["counts"], "G-P", item["all_paths"]["G_minus_P"])
            print("G-U", item["coverage"]["G_minus_U"]["DU"])
    print("verified", sha256(encoded).hexdigest())
