"""Read-only imports from the sealed G5.2 candidate, never its command driver."""
from pathlib import Path
import sys,os,json,hashlib
ROOT=Path(__file__).resolve().parent
LINE=ROOT.parent
BASE=LINE/'G5_2_v1'
VERSION='G5.3 / v4.r3'
def bootstrap():
    sys.path[:0]=[str(BASE/'r2'),str(BASE/'lab'),str(BASE)]
    import runtime52,channel,g52,lab.typed,admission52
    for mod in (runtime52,channel,g52,lab.typed,admission52):
        if not Path(mod.__file__).resolve().is_relative_to(BASE):raise RuntimeError('cross-version import')
    return runtime52
