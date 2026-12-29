"""Verify the standalone codex-g E1 environment. No native clients are executed."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

LINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LINE / "tools"))
import native_guard as guard

# Freeze the E1 import. Intentionally no automatic sync from a sibling project.
SOURCE_LOCK = "ed3a36613a092f1400af401d0369c5e1f4526a24f1e24cece375b2060f980fb2"
WHEEL_LOCK = "628165b18817b9468d485beb9b16c09d9376a9fd89bf7cb6a3257f43a7c95baa"
CORE = ("g53.py", "runtime53.py", "context53.py", "transport/controller53.py")

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def digest(path):
    check(path.is_file() and path.resolve()==path and path.stat().st_nlink==1, "linked or missing input")
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def private(p):
    check(p.is_dir() and p.resolve()==p and p.stat().st_uid==os.getuid()
          and stat.S_IMODE(p.stat().st_mode)==0o700, "private directory required")

def verify_files():
    check(sys.flags.no_site and sys.dont_write_bytecode and sys.flags.isolated and __debug__,
          "run with sh check.sh")
    check(sys.platform=="darwin" and os.uname().machine=="arm64" and
          sys.version_info[:3]==(3,12,2), "Mac arm64 / Python 3.12.2 required")
    check(Path(sys.executable)==LINE/".venv/bin/python3" and
          Path.cwd()==LINE and Path(os.environ["HOME"])==LINE/"state", "isolated environment required")
    for d in ("runtime","runs","logs","state"):
        private(LINE/d)
    meta=LINE/"env/origin.json"
    wheels=LINE/"env/wheels.json"
    check(digest(meta)==SOURCE_LOCK and digest(wheels)==WHEEL_LOCK, "unexpected lock change")
    origin=json.loads(meta.read_text())["files"]
    deps=json.loads(wheels.read_text())
    expected={key:row["copy"] for key,row in origin.items()}
    for f in CORE:
        row=origin["src/G5_3_v1/"+f]
        check(row["copy"]==row["source"],"changed frozen module "+f)
    for group in deps["wheels"].values():
        expected.update({"env/vendor/"+k:v for k,v in group["files"].items()})
    expected.update({"env/meter_cache/"+k:v for k,v in deps["vocab"].items()})
    actual={}
    for rel in ("src","env/vendor","env/reference","env/meter_cache"):
        base=LINE/rel
        check(base.resolve()==base, "linked tree")
        for p in base.rglob("*"):
            check(not p.is_symlink(),"linked input")
            if not p.is_dir() and p.name!=".DS_Store":
                actual[str(p.relative_to(LINE))]=digest(p)
    check(actual==expected, "unexpected file, version or dependency drift")
    return dict(source_lock=SOURCE_LOCK, wheel_lock=WHEEL_LOCK, exact_core=list(CORE),
                tracked_inputs=len(actual), packages=sorted(deps["wheels"]),
                python="3.12.2", architecture="arm64", codex="0.179.0", graph="G5.3 / v4.r3")

def run_probe(box,track,restore=False):
    env={key:str(box/name) for key,name in guard.DIRECTORIES.items()}
    env.update(PATH="/usr/bin:/bin",LANG="en_US.UTF-8")
    args=[guard.SANDBOX]
    for key,path in dict(ARM=box,LINE=LINE,INTERPRETER=guard.PYTHON,
                         SRC=LINE/"src",VENDOR=LINE/"env/vendor",CACHE=LINE/"env/meter_cache").items():
        args.extend(["-D",key+"="+str(path)])
    policy=guard.PROFILE+"""
(allow file-read* (subpath (param "SRC")) (subpath (param "VENDOR")) (subpath (param "CACHE")))
"""
    # SQLite checks the directory chain with lstat. No parent listing or file data.
    for idx, parent in enumerate(box.parents):
        if not parent.is_relative_to("/Users"):
            continue
        key="METADIR"+str(idx)
        args.extend(["-D",key+"="+str(parent)])
        policy+='(allow file-read-metadata (literal (param "'+key+'")))\n'
    args.extend(["-p",policy,guard.PYTHON,"-I","-S","-B"])
    if restore:
        args.extend([str(LINE/"src/G5_2_v1/lab/cold.py"),str(box)])
    else:
        args.extend(["-c",(LINE/"tools/isolated_probe.py").read_text(),str(LINE),box.name,track])
    result=subprocess.run(args, env=env, cwd=box, stdin=subprocess.DEVNULL,
                          capture_output=True,timeout=45)
    if result.returncode:
        detail=result.stderr.decode(errors="replace").replace(str(LINE),"<line>")[-1200:]
        raise RuntimeError(f"sandbox {box.name} {track} restore={restore} failed ({result.returncode})\n{detail}")
    return json.loads(result.stdout)

def pair(track):
    with tempfile.TemporaryDirectory(dir=LINE/"runtime",prefix="codex-g-") as tmp:
        parent=Path(tmp)
        arms={}
        outside=parent/"outside"
        outside.write_bytes(b"guard")
        for arm in ("A","D"):
            box=parent/arm
            box.mkdir(mode=0o700)
            (box/"sentinel").write_text(arm)
            for name in set(guard.DIRECTORIES.values())-{"home"}:
                (box/name).mkdir(mode=0o700)
        for arm in ("A","D"):
            box=parent/arm
            row=run_probe(box,track)
            check(row["arm"]==arm and row["simulated"] and row["track"]==track, "wrong fixture")
            if arm=="D":
                sealed=row.pop("recovery")
                cold=run_probe(box,track,restore=True)
                check(all(cold[key]==value for key,value in sealed.items()),"different reopened graph")
                row["fresh_interpreter_restore"]=True
            arms[arm]=row
        check(outside.read_bytes()==b"guard" and all((parent/k/"sentinel").read_text()==k
              for k in ("A","D")), "sandbox boundary crossed")
        keys=("inputs","version","goal","public","common_tools","first_bytes","files","tool_receipts")
        check(all(arms["A"][k]==arms["D"][k] for k in keys), "unequal A and D")
    check(not parent.exists(), "unremoved probe")
    return dict(arms=arms, same_public_input_and_tools=True, cleaned=True)

def main():
    os.umask(0o077)
    check(sys.argv[1:] in ([],["--static"],["--sandbox"]), "unsupported option")
    report=dict(environment="codex-g/E1", mode="offline", experiment_started=False,
                model_calls=0, paid_usd=0, client_started=False, live_ready=False)
    report["inputs"]=verify_files()
    if sys.argv[1:]!=["--sandbox"]:
        p=subprocess.run([sys.executable,"-I","-S","-B","native/audit_pair.py"],
                         capture_output=True,text=True,timeout=90)
        check(p.returncode==0 and "Verified A and D" in p.stdout, "native verification failed\n"+p.stderr[-500:])
        report["native_receipt_sha256"]=digest(LINE/"native/receipt.json")
    if sys.argv[1:]!=["--static"]:
        p=subprocess.run([sys.executable,"-I","-S","-B","tools/native_guard.py"],
                         capture_output=True,text=True,timeout=55)
        check(p.returncode==0,"macOS isolation check failed\n"+p.stdout[-500:]+p.stderr[-500:])
        report["isolation"]=json.loads(p.stdout)
        check(report["isolation"]["ok"], "invalid guard result")
        report["fixtures"]={track:pair(track) for track in ("tag","plugin")}
        check(report["inputs"]==verify_files(),"environment changed during checks")
    report["scope"]=sys.argv[1].lstrip("-") if sys.argv[1:] else "full-offline"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2))

if __name__=="__main__":
    main()
