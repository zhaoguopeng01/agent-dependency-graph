"""Mac entry for the independent StateChangeBench evaluation. Default is offline."""
from pathlib import Path
import os
import sys
import argparse
import json
import re

HOME=Path(__file__).resolve().parent
ROOT=HOME.parents[2]
SG=ROOT/"04_方法与代码/对照方法/StateGraph"
BANK=ROOT/"03_题库与标注"
LAB=ROOT/"05_实验记录"
INPUT=BANK/"题面/StateChangeBench-v5.jsonl"
ALLOWED=[LAB/"SG-ENV-001/原始记录/integrity.json",LAB/"G55-SCB-ENV-001/原始记录/summary.json"]

def setup(command,folder):
    if not (sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode and __debug__):
        raise SystemExit("Use the project Python 3.12 with -ISB")
    keep={k:v for k,v in os.environ.items() if k in {"TMPDIR","LANG","LC_ALL","TZ","HOME"}}
    os.environ.clear()
    os.environ.update(keep,PATH="/usr/bin:/bin",PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                      OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    os.umask(0o077)
    sys.path[:0]=[str(HOME),str(HOME.parent/"StateChangeBench"),str(SG/"paper_snapshot"),
                  str(SG),str(SG/".venv/lib/python3.12/site-packages")]
    scoring=command=="score"
    def audit(event,args):
        if event in {"os.system","os.exec","os.posix_spawn","subprocess.Popen","socket.sendto"}:
            raise PermissionError("No external process or datagram")
        if event in {"socket.connect","socket.getaddrinfo"} and command not in {"access","run"}:
            raise PermissionError("Offline")
        if event=="open" and isinstance(args[0],(str,bytes)):
            path=Path(os.fsdecode(args[0])).resolve()
            if not scoring:
                if (path.is_relative_to(BANK) and not (path==INPUT and command in {"preflight","plan","run"})
                    or any(path.is_relative_to(SG/x) for x in ["freeze","research_snapshot","upstream"])
                    or path.is_relative_to(SG/"paper_snapshot") and not path.is_relative_to(SG/"paper_snapshot/stategraph")
                    or path.is_relative_to(LAB) and path not in ALLOWED and
                       (not folder or not path.is_relative_to(folder))):
                    raise PermissionError("Cross-phase read denied")
    sys.addaudithook(audit)
    if not scoring:
        try:sys.audit("open",str(BANK/"答案与解析/StateChangeBench-v5/impact.jsonl"),"r",0)
        except PermissionError:pass
        else:raise RuntimeError("Missing label guard")
    if command not in {"access","run"}:
        try:sys.audit("socket.connect",None,None)
        except PermissionError:pass
        else:raise RuntimeError("Missing network guard")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=("preflight","integration","tests","access","plan","run","score"))
    p.add_argument("--rounds",type=int)
    p.add_argument("--per-arm-cents",type=int)
    p.add_argument("--max-requests",type=int)
    p.add_argument("--batch")
    p.add_argument("--approved-plan")
    p.add_argument("--seal")
    a=p.parse_args()
    folder=None
    if a.command in {"run","score"}:
        if not re.fullmatch(r"SCB-LIVE-[A-Za-z0-9-]{1,48}",a.batch or ""):p.error("Supply a new SCB-LIVE- batch name")
        folder=LAB/a.batch
        if folder.resolve()!=folder:p.error("Invalid batch path")
    if a.command in {"run","plan"} and not all([a.rounds,a.per_arm_cents,a.max_requests]):
        p.error("Explicit --rounds, --per-arm-cents and --max-requests required")
    if a.command=="run" and not a.approved_plan:p.error("Missing approved plan digest")
    if a.command=="score" and not a.seal:p.error("Supply independent receipt")
    setup(a.command,folder)
    if a.command=="tests":
        import pytest
        raise SystemExit(pytest.main(["-q","-p","no:cacheprovider","--import-mode=importlib",
                                     "--tb=short",str(HOME)]))
    import evaluation as ev
    if a.command=="preflight":return ev.preflight()
    if a.command=="integration":
        from synthetic import integration
        return integration()
    if a.command=="access":
        with ev.provider.session() as client:return ev.provider.access(client)
    if a.command=="score":
        report=ev.score(folder,a.seal)
        ev.write(folder/"assessment.json",report)
        return dict(file=str(folder/"assessment.json"),alignment_failures=len(report["alignment_errors"]),
                    scored=bool(report["scores"]))
    cases=ev.registered()
    plan=ev.plan(cases,a.rounds,a.per_arm_cents,a.max_requests)
    pin=ev.digest(ev.encode(plan))
    if a.command=="plan":
        return dict(plan_sha256=pin,scope=plan["scope"],model=plan["protocol"]["model"],
                    resources=plan["protocol"]["resources"],rounds=a.rounds,real_requests=0)
    ev.demand(a.approved_plan==pin,"Unapproved or changed plan")
    return dict(batch=a.batch,seal_sha256=ev.execute(folder,cases,plan),scores=None)

if __name__=="__main__":
    try:
        print(json.dumps(main(),sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False))
    except Exception as exc:
        if len(sys.argv)>1 and sys.argv[1] in ("run","access"):
            from provider import ProtocolFailure
            msg=str(exc) if isinstance(exc,ProtocolFailure) else type(exc).__name__
            raise SystemExit("Stopped without printing request or key. "+msg) from None
        raise
