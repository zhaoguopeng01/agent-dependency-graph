"""仅汇总公开 ChainSWE unique 子集的结构，不读取题意和解答，不运行环境。

python3 -B inventory.py --fetch  只对公开元数据接口发出固定的 GET 请求
python3 -B inventory.py          离线复算结构计数
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess

ROOT = Path(__file__).resolve().parent
META = ROOT / "chains_unique_metadata.json"
TOTAL = ROOT / "chains_unique_counts.json"
API = "https://huggingface.co/api/datasets/C-lister/ChainSWE"
URL = "https://datasets-server.huggingface.co/rows?dataset=C-lister%2FChainSWE&config=default&split=unique"
EXPECTED = "dcaa484"

def public_get(url):
    # Disable local curl config. Only fixed public GETs, no login, file upload, or remote execution.
    data = subprocess.check_output(["curl", "-q", "--fail", "--silent", "--show-error",
                                    "--max-time", "30", "--retry", "1", url])
    return json.loads(data), sha256(data).hexdigest()

def fetch():
    sha = public_get(API)[0]["sha"]
    assert sha.startswith(EXPECTED), "公开版本已改变，请单独核验版本"
    pages, rows, n = [], [], 213
    while len(rows) < n:
        off = len(rows)
        d, digest = public_get(URL + f"&offset={off}&length={min(50, n-off)}")
        assert d["num_rows_total"] == n
        assert d["rows"]
        pages.append(dict(offset=off, n=len(d["rows"]), response_sha256=digest))
        for page_row in d["rows"]:
            assert page_row["row_idx"] == len(rows)
            allowed = ("repo", "length", "source", "swebench_instance_ids", "base_commit", "continuous_id")
            assert not set(allowed).intersection(page_row.get("truncated_cells", []))
            src = page_row["row"]
            rows.append({name:src[name] for name in allowed})
    assert public_get(API)[0]["sha"] == sha
    return dict(dataset="C-lister/ChainSWE", revision_before_after=sha, split="unique",
                url=URL, pages=pages, rows=rows)

def tally(data):
    rows=data["rows"]
    assert data["revision_before_after"].startswith(EXPECTED)
    assert len(rows)==sum(p["n"] for p in data["pages"])==213
    assert len({r["continuous_id"] for r in rows}) == len(rows)
    assert all(len(r["swebench_instance_ids"]) == r["length"] for r in rows)
    repos=Counter(r["repo"].casefold() for r in rows)
    owners=Counter(k.split("/")[0] for k in repos)
    issues=Counter(i.casefold() for r in rows for i in r["swebench_instance_ids"])
    lengths=Counter(str(r["length"]) for r in rows)
    sizes=Counter(str(v) for v in repos.values())
    return dict(n_sequences=len(rows), n_repos=len(repos), n_owners=len(owners),
               n_issue_positions=sum(issues.values()), n_distinct_issue_ids=len(issues),
               n_issue_ids_repeated=sum(1 for i in issues.values() if i>1),
               n_distinct_base_commits=len({r["base_commit"] for r in rows}),
               sequence_length_counts=dict(sorted(lengths.items())),
               sequences_per_repository_counts=dict(sorted(sizes.items())),
               top_repos=dict(repos.most_common(8)),
               repos_with_chain_len_ge_4=len({r["repo"].casefold() for r in rows if r["length"]>=4}),
               owners_with_chain_len_ge_4=len({r["repo"].casefold().split("/")[0] for r in rows if r["length"]>=4}),
               repos_with_chain_len_ge_5=len({r["repo"].casefold() for r in rows if r["length"]>=5}),
               source_counts=dict(Counter(r["source"] for r in rows)))
def main():
    args = argparse.ArgumentParser()
    args.add_argument("--fetch", action="store_true")
    live = args.parse_args().fetch
    data = fetch() if live else json.loads(META.read_text())
    counts = tally(data)
    if live:
        META.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
        TOTAL.write_text(json.dumps(counts,ensure_ascii=False,indent=2)+"\n")
    else:
        assert counts == json.loads(TOTAL.read_text())
    print(json.dumps(counts,ensure_ascii=False,indent=2))
if __name__ == "__main__":
    main()
