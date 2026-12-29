"""只核对公开说明的固定版本与关键所在行，无受试模型。"""
from pathlib import Path
import subprocess, json, re, hashlib
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent.parent/"G5_任务与接入调研_v1"/"task_spec_index.json"
rev="3500478e740d42583277c2658aa7729eb36e10f4"
index=json.loads(OLD.read_text())
assert index["revision"]==rev
for item in ("01","02","03","04"):
    suffix="navidrome_navidrome_v0.57.0_v0.58.0/srs/milestone_003_sub-"+item+"/SRS.md"
    url="https://huggingface.co/datasets/DeepCommit-ai/SWE-Milestone-data/resolve/"+rev+"/"+suffix
    raw=subprocess.check_output(["curl","-q","--fail","--silent","--show-error","--max-time","30",
                                 "--location","--proto","=https","--max-redirs","4",url])
    assert hashlib.sha256(raw).hexdigest()==index["sources"][suffix]["sha256"]
    print(item,"sha256 ok")
    for i,line in enumerate(raw.decode().splitlines(),1):
        if re.search(r"preselect|pre-select|no libraries|existing user|omitt|empty (?:list|array|set|association|selection)|unassigned|default (?:librar|assign)|not loaded",line,re.I):
            print(i,line[:220])
