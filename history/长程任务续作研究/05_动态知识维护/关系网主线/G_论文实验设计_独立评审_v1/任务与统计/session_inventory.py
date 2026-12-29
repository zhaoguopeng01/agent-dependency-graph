"""仅汇总公开 Momento 合成任务的前史长度和重合，不输出会话、动作或评分内容。"""
import argparse,json,subprocess
from hashlib import sha256
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parent
META=ROOT/"session_structure.json"
TOTAL=ROOT/"session_counts.json"
BASE="https://huggingface.co/datasets/adrilmanurung/momento"
def get(url):
    return subprocess.check_output(["curl","-q","--fail","--silent","--show-error","--max-time","30",
                                    "--location","--proto","=https","--max-redirs","4",url])
def digest(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fetch():
    sha=json.loads(get("https://huggingface.co/api/datasets/adrilmanurung/momento"))["sha"]
    assert sha.startswith("f40f733")
    url=BASE+"/resolve/"+sha+"/scenarios.jsonl"
    raw=get(url)
    rows=[]
    for line in raw.splitlines():
        if not line.strip(): continue
        obj=json.loads(line)
        rows.append(dict(task_id=obj["task_id"],user=digest(obj["user_id"]),n_images=len(obj.get("images") or []),
                         session_ids=[digest(s) for s in obj["sessions"]]))
    return dict(url=url,sha256=sha256(raw).hexdigest(),rows=rows)
def tally(d):
    rows=d["rows"]
    assert len(rows)==len({r['task_id'] for r in rows})==161
    users=Counter(r["user"] for r in rows)
    hist=Counter(s for r in rows for s in r["session_ids"])
    def stats(sub):
        return dict(tasks=len(sub),user_labels=len({r["user"] for r in sub}),
                    prior_sessions=dict(sorted(Counter(str(len(r["session_ids"])) for r in sub).items())))
    return dict(all=stats(rows),no_image_field=stats([r for r in rows if r["n_images"]==0]),
                no_image_field_ge_3_prior=stats([r for r in rows if not r["n_images"] and len(r["session_ids"])>=3]),
                user_labels_most_tasks=max(users.values()),prior_session_positions=sum(hist.values()),
                distinct_full_session_objects=len(hist),repeated_full_session_objects=sum(k>1 for k in hist.values()))
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--fetch",action="store_true")
    live=cli.parse_args().fetch
    d=fetch() if live else json.loads(META.read_text())
    counts=tally(d)
    if live:
        META.write_text(json.dumps(d,indent=2)+"\n")
        TOTAL.write_text(json.dumps(counts,indent=2)+"\n")
    else:
        assert counts==json.loads(TOTAL.read_text())
    print(json.dumps(counts,indent=2))
