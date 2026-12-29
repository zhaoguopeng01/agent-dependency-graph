"""Python -IB entry. Evaluation is a separate process and cannot call the backend."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
G = HERE.parent/"G6.0"
OLD = HERE.parent/"关系网适配/StateChangeBench正式评测"
BANK = ROOT/"03_题库与标注"
SOURCE = BANK/"题面/StateChangeBench-v5.jsonl"
LAB = ROOT/"05_实验记录"
ENTRY = LAB/"G60-SCB-ENTRY-001"
RUN = LAB/"G60-SCB-FIVE-001"


def setup(mode):
    if sys.version_info[:2]!=(3,12) or not sys.dont_write_bytecode or not sys.flags.isolated:
        raise SystemExit("Use project Python -IB")
    keep = {k:os.environ[k] for k in ("HOME","TMPDIR","LANG","LC_ALL","TZ") if k in os.environ}
    os.environ.clear()
    os.environ.update(keep,PATH="/usr/bin:/bin",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
                      OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",TOKENIZERS_PARALLELISM="false",
                      PYTHON_DOTENV_DISABLED="1",HF_HUB_DISABLE_TELEMETRY="1")
    os.umask(0o077)
    sys.path[:0]=[str(HERE),str(G),str(OLD)]
    live=mode in ("probe","live")
    def guard(event,args):
        if event in ("os.system","os.exec","os.posix_spawn","socket.sendto"):
            raise PermissionError("No shell or datagram")
        if event in ("socket.connect","socket.getaddrinfo") and not live:
            raise PermissionError("Offline")
        if event=="open" and mode not in ("score","tests") and isinstance(args[0],(str,bytes)):
            path=Path(os.fsdecode(args[0]))
            if not path.is_absolute() or str(ROOT) in str(path) or ".." in path.parts:
                path=path.resolve()
                if (path.is_relative_to(BANK) and not (mode in ("plan","live","verify") and path==SOURCE)
                        or path.is_relative_to(LAB) and not (
                            path.is_relative_to(ENTRY) or path.is_relative_to(RUN))
                        or path.is_relative_to(ROOT/"06_证据与结论")):
                    raise PermissionError("No labels or prior evidence")
    sys.addaudithook(guard)
    if mode not in ("score","tests"):
        try: sys.audit("open",str(BANK/"答案与解析/a.json"),"r",0)
        except PermissionError: pass
        else: raise RuntimeError("No label boundary")


if __name__ == "__main__":
    mode,*args=sys.argv[1:]
    if mode not in ("probe","live","tests","plan","verify","score"):
        raise SystemExit("unknown mode")
    setup(mode)
    if mode=="tests":
        import unittest
        suite=unittest.TestLoader().discover(str(HERE),pattern="test*60.py")
        test=unittest.TextTestRunner(verbosity=2).run(suite)
        if not test.wasSuccessful() or not test.testsRun or test.skipped: raise SystemExit(1)
    else:
        import runner60
        runner60.main(mode,args)

