"""Read a public GH Archive gzip stream from stdin. Retain only target issue openings."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

archive = sys.argv[1]
targets = {"2024-05-02-17": {67143}, "2024-06-04-16": {67812, 67813, 67814}, "2024-06-04-17": {67819}}[archive]
output = {}
with gzip.GzipFile(fileobj=sys.stdin.buffer) as stream:
    for line in stream:
        if b"golang/go" not in line or b"IssuesEvent" not in line:
            continue
        event = json.loads(line)
        if (event["type"] != "IssuesEvent" or event["repo"]["name"] != "golang/go"
                or event["payload"]["action"] != "opened"):
            continue
        issue = event["payload"]["issue"]
        key = issue["number"]
        if key not in targets:
            continue
        assert key not in output
        assert issue["created_at"].startswith(archive[:10] + "T" + archive[11:])
        body = issue["body"]
        output[key] = {
            "number": key, "issue_id": issue["id"], "event": event["id"],
            "created_at": issue["created_at"], "event_at": event["created_at"],
            "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "url": issue["html_url"], "source": "https://data.gharchive.org/" + archive + ".json.gz",
            "body": body,
        }
if set(output) != targets:
    raise SystemExit("Missing opening record for " + str(targets - set(output)))
target = Path(__file__).resolve().parent / "source" / ("opened_" + archive + ".json")
target.write_text(json.dumps(list(output.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(archive, "retained only", sorted(output))
