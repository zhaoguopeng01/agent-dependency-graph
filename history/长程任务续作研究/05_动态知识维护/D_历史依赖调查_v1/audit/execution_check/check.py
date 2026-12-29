"""只读 F23732 有原表的匿名工单与 2025-05 原始邮件，独立复算清单。"""
import csv
import email.policy
import hashlib
import io
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "sources" / "airflow_2025-05.mbox"
BLIND = ROOT / "audit" / "blind3b" / "set2.json"
PREFIX = "apache-airflow-providers-"
URL = "https://pypi.org/project/" + PREFIX
ARCHIVE = SOURCE.read_bytes()
assert hashlib.sha256(ARCHIVE).hexdigest() == json.loads(SOURCE.with_suffix(".json").read_bytes())["sha256"]
pieces = re.split(rb"(?m)^From dev-return-(\d+)-[^\n]*\n", ARCHIVE)
mail = {"F" + pieces[i].decode(): i for i in range(1, len(pieces), 2)}
assert 2 * len(mail) + 1 == len(pieces)
evidence = []


def read(key, day):
    i = mail[key]
    msg = email.message_from_bytes(pieces[i+1], policy=email.policy.default)
    body = msg.get_body(preferencelist=("plain",)).get_content()
    assert day in str(msg["Subject"])
    links = re.findall(re.escape(URL) + r"([A-Za-z0-9._-]+)/([0-9.]+(?:rc\d+)?)/", body)
    assert len(links) == body.count(URL) == len({s for s, v in links})
    evidence.append(dict(id=key, mbox_item=(i+1)//2, subject=str(msg["Subject"]), links=len(links)))
    return body, links


def fold(s):
    return re.sub(r"[-_.]+", "-", s).lower()


def save(name, rows):
    f = io.StringIO(newline="")
    w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    data = f.getvalue().encode("utf-8-sig")
    path = HERE / name
    if path.exists():
        if data != path.read_bytes():
            raise ValueError(name + " 与既有记录不符，未覆盖")
    else:
        with path.open("xb") as dest:
            dest.write(data)
    print(name, len(rows), hashlib.sha256(data).hexdigest())


# 先按结构化字段生成两份清单。此处完全不使用后续公告或研究判定。
may14, may20 = "May 14, 2025", "May 20, 2025"
orders = [r for r in json.loads(BLIND.read_bytes()) if r["decision"] == "F23732" and r["manifest"]]
assert len(orders) == len({r["code"] for r in orders}) == 4
source = {k: read(k, may14)[1] for k in sorted({r["manifest"] for r in orders})}
decision, _ = read("F23732", may14)
assert source["F23700"] == source["F23731"] and len(source["F23700"]) == 93
assert "Provider cncf.kubernetes has been excluded from the release." in decision
lists, stats = [], []
for order in orders:
    key, code, excludes = order["manifest"], order["code"], order["exclude"]
    assert key in order["sources"] and excludes == ["cncf.kubernetes"]
    candidates = source[key]
    assert all(rc.endswith("rc1") for _, rc in candidates)
    for policy, identity in (("literal", str), ("folded", fold)):
        by_name = {identity(name) for name, _ in candidates}
        assert len(by_name) == len(candidates)
        omit = {identity(x) for x in excludes}
        kept = [(n, rc) for n, rc in candidates if identity(n) not in omit]
        row = dict(code=code, manifest=key, policy=policy)
        for name, rc in kept:
            lists.append(dict(**row, package=PREFIX+name, candidate=rc, target=rc[:-3]))
        stats.append(dict(**row, exclude=" ".join(excludes), unmatched=" ".join(sorted(omit-by_name)),
                          candidates=len(candidates), removed=len(candidates)-len(kept), kept=len(kept)))

# 两批公告仅供事后对照。保留候选号，不能只凭最终版本号归因。
_, this_round = read("F23733", may14)
_, next_vote = read("F23756", may20)
later, _ = read("F23786", may20)
_, next_round = read("F23787", may20)
assert "have been accepted" in later and len(this_round) == 92
assert next_vote == [("cncf-kubernetes", "10.5.0rc2")] and next_round == [("cncf-kubernetes", "10.5.0")]
actual = {(PREFIX+n, v) for n, v in this_round}
for row in stats:
    outputs = {(x["package"], x["target"]) for x in lists
               if (x["code"], x["policy"]) == (row["code"], row["policy"])}
    assert len(outputs) == row["kept"] and not (actual - outputs)
    diff = outputs - actual
    assert diff == (set() if row["policy"] == "folded" else {(PREFIX+next_round[0][0], next_round[0][1])})
    row.update(extra_vs_F23733=" ".join(f"{n}=={v}" for n, v in sorted(diff)),
               missing_vs_F23733=len(actual-outputs))
save("summary.csv", stats)
save("delivery.csv", lists)
save("evidence.csv", evidence)
