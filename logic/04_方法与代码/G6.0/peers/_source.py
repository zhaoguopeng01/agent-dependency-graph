"""Source binding shared by both arms. Import only the pinned, local modules."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SG = HERE.parents[1] / "对照方法/StateGraph"
ADAPTER = HERE.parents[1] / "关系网适配/StateChangeBench"
SNAP = SG / "paper_snapshot"


def verify_sources():
    cup = json.loads((HERE/'cup-source.json').read_text())
    sg = json.loads((HERE/'sg-source.json').read_text())
    for root, files in ((HERE/'_cup', cup['sha256']), (HERE.parents[1], sg)):
        for src, digest in files.items():
            if sha256((root / src).read_bytes()).hexdigest() != digest:
                raise ImportError('source mismatch: ' + src)
    return {'CUPMem': len(cup['sha256']), 'V3': len(sg)}


verify_sources()
sys.path[:0] = [str(SG), str(SNAP)]
try:
    from sg import replay
    from sg.inputs import digest, encode, demand, validate_source
finally:
    del sys.path[:2]

for src in (replay.ext, replay.rev, replay.cand, replay.typ, replay.ver,
            replay.alt, replay.cas, replay.gate, replay.calc):
    if Path(src.__file__).resolve().parent != SNAP/'stategraph/state':
        raise ImportError(f"non-pinned V3 module: {src.__file__}")
if Path(replay.__file__).resolve() != SG/'sg/replay.py':
    raise ImportError('unrecognized replay implementation')

# No sys.path addition for unqualified 'common' or 'sg_adapter' modules.
_spec = spec_from_file_location('peers_scb_common', ADAPTER/'common.py')
common = module_from_spec(_spec)
_spec.loader.exec_module(common)
