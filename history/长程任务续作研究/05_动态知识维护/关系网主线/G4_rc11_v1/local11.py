from pathlib import Path
import sys,hashlib,json
ROOT=Path(__file__).resolve().parent
P10=ROOT.parent/'G4_rc10_v1'
sys.path.insert(0,str(P10))
from base10 import fp,fmt,sha,require,tokens,PRE
def read(path):return json.loads(Path(path).read_text())
def pin(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,d):
    Path(p).parent.mkdir(exist_ok=True,parents=True)
    with Path(p).open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2)
