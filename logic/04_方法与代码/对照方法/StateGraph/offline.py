"""Local-only launcher for StateGraph audits. No model adapters are registered."""
import os
import shutil
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

BASE = Path(__file__).resolve().parent
def offline_guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto",
                 "os.system", "subprocess.Popen", "os.posix_spawn", "os.exec"}:
        raise RuntimeError(f"Offline StateGraph check blocked {event}")

def main():
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit("Run .venv/bin/python -IB offline.py ...")
    if Path(sys.prefix).resolve() == Path(sys.base_prefix).resolve():
        raise SystemExit("A project venv is required.")
    keep = {k:os.environ[k] for k in ("TMPDIR","LC_ALL","LANG","TZ") if k in os.environ}
    os.environ.clear()
    os.environ.update(keep, PATH="/usr/bin:/bin", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                      GRAPHITI_TELEMETRY_ENABLED="false", PYTHON_DOTENV_DISABLED="1",
                      OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    sys.addaudithook(offline_guard)
    os.chdir(BASE)
    command, *args = sys.argv[1:] or ["check"]
    if command in {"early-tests","snapshot-tests","tests","staged-tests"}:
        import pytest
        if command == "early-tests":
            paths = ["upstream/src","upstream"]
            dest = "upstream/tests"
        elif command in {"snapshot-tests","staged-tests"}:
            paths = ["paper_snapshot","freeze","freeze/baselines/graphiti"]
            dest = "paper_snapshot/stategraph/tests"
        else:
            paths = ["paper_snapshot","."]
            dest = "tests"
        with ExitStack() as stack:
            if command == "staged-tests":
                # Unmodified test files resolve three absent scripts relative to __file__.
                # Stage them outside both git checkouts and use no benchmark files.
                tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
                for source, directory in (("paper_snapshot","stategraph"),("freeze","scripts")):
                    shutil.copytree(BASE/source/directory,tmp/directory)
                paths[0] = tmp
                dest = str(tmp/"stategraph/tests")
            sys.path[:0] = [str(BASE / x) for x in paths]
            raise SystemExit(pytest.main(["-p","no:cacheprovider","--import-mode=importlib",
                              "--continue-on-collection-errors","-q","--tb=short",dest, *args]))
    sys.path[:0] = [str(BASE / "paper_snapshot"),str(BASE)]
    from sg.workbench import run
    run(command,args)

if __name__ == "__main__":
    main()
