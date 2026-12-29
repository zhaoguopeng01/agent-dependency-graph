"""G5.5 two-epoch example from the archived guide. All files are temporary."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE/"history/长程任务续作研究/05_动态知识维护/关系网主线/G5_5_v1"))
from g55 import G55

source, other, draft = "inputs/A.md", "inputs/B.md", "work/report.md"


def policy(name, effect, **extras):
    return dict(id=name, issuer="owner", action="publish", purpose="report",
                effect=effect, text="Rule " + name, **extras)


with TemporaryDirectory() as folder:
    root = Path(folder).resolve()
    g = G55(root)
    try:
        g.publish(1, {source:"Alpha\n73%",other:"Beta\n73%"}, "Review Alpha",
                  rules=[policy("pause","deny")])
        for doc in (source, other):
            g.read(doc, lo=2, hi=2)
        g.write(draft, "Draft\nAlpha rate 73%.", uses=[
            dict(purpose="report",action="publish",first=2,last=2,
                 origins=[dict(path=source,first=2,last=2)])])
        seal = g.end_stage()
    finally:
        g.close()
    g = G55.resume(root, seal)
    try:
        g.publish(2, {source:"Alpha\n40%",other:"Beta\n73%"}, "Review Alpha again",
                  rules=[policy("resume","allow",supersedes="pause")])
        status = g.constraint("publish","report")["status"]
        targets = g.review()["union"]
        if status != "allow" or draft not in targets:
            raise RuntimeError((status,targets))
        print("Permission",status,"| Drafts requiring review",targets)
        print("Alpha 73% -> 40%. The unchanged 73% for Beta does not support Alpha.")
        g.end_stage()
    finally:
        g.close()
