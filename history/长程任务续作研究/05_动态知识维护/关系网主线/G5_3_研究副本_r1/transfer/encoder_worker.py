"""Separate pinned encoder process. Input consists only of unique old strings."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'论文实验线/离线接入_v4'))
from common.util import enforce
from common.encoder import Encoder
enforce()
data=json.load(sys.stdin)
e=Encoder()
vec=e.encode(data)
print(json.dumps(dict(vectors=vec,fingerprint=e.fingerprint,stats=e.stats)))
