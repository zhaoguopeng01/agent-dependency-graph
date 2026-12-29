"""Check four original, later-edited resolutions using the hourly public issue archive."""
import json
import gzip
import sys
from capture import SRC, row, jsonlines
records = [json.loads(s) for s in (SRC/"annual_notices.jsonl").read_text(encoding="utf-8").splitlines()]
targets = {x["url"] for x in records if x["created_at"]!=x["updated_at"]}
assert len(targets)==4
kept = []
with gzip.GzipFile(fileobj=sys.stdin.buffer) as stream:
    for line in stream:
        if b"golang/go" not in line or b"IssueCommentEvent" not in line:
            continue
        v = json.loads(line)
        if v["type"]!="IssueCommentEvent" or v["repo"]["name"]!="golang/go" or v["payload"]["action"]!="created":
            continue
        comment = v["payload"]["comment"]
        if comment["html_url"] in targets:
            kept.append(dict(row(comment),event=v["id"],source="https://data.gharchive.org/2024-09-18-22.json.gz"))
assert {e["url"] for e in kept}==targets
(SRC/"notices_as_posted.jsonl").write_text(jsonlines(kept),encoding="utf-8")
print("Retained original notices only", len(kept))
