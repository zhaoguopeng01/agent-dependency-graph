"""Read a single anonymized case across methods, including failures."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "logic/05_实验记录/G60-SCB-FIVE-001"
AUDIT = ROOT / "logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核"


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def show(n):
    case = f"SCB_{n:03}"
    group = [x for x in rows(RUN/"逐题核对.csv") if x["case_id"] == case]
    if len(group) != 5:
        raise ValueError(case)
    print(case, group[0]["depth"], "  execution = no prediction, projection = unaligned")
    for x in group:
        print(f"{x['method']:16s} {x['outcome']:12s} calls={x['calls']:>2} "
              f"{x['last_stage']} {x['error']} {x['reason']} {x['source_duplicate']}")
    print("G6.0   row   stage / event")
    for e in map(json.loads,(RUN/"ledgers"/(case+"-g60.jsonl")).read_text(encoding="utf-8").splitlines()):
        if e["event"] == "request":
            print(f"  {e['row']:8d}   {e['stage']}")
        elif e["event"] == "decoded":
            print(f"  {e['row']:8d}   {json.dumps(e['structure'],ensure_ascii=False)}")
        elif e["event"] in {"failure","native"}:
            print(f"  {e['row']:8d}   {e['event']} {json.dumps(e.get('final',e),ensure_ascii=False)}")
    print("Post-run annotations only")
    for x in rows(AUDIT/"52项下游追踪.csv"):
        if x["题号"] == case:
            print(" | ".join(f"{k}={x[k] or '—'}" for k in
                             ("目标","距根","历史同向路线","反查同向提名","原生状态","本轮正式该项")))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number",type=int,choices=range(1,51),metavar="1..50")
    show(parser.parse_args().number)
