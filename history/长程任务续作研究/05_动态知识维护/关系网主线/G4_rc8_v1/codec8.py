"""UTF-8 compact JSON with shared exact strings, no opaque binary for the reader."""
from pathlib import Path
import os,sys,json,hashlib
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,'/private/tmp/p2_django_meter313_1219')
os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT.parents[1]/'C_P2_Django_v1/meter_cache')
import tiktoken
enc=tiktoken.get_encoding('o200k_base')

def fmt(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)
def sha(txt):
    return hashlib.sha256(txt.encode()).hexdigest()
def tokens(text):
    return len(enc.encode_ordinary(text))
def pack(obj):
    raw=fmt(obj)
    if json.loads(raw)!=obj:raise ValueError('JSON types only')
    # Exact text, references and scope are never shortened or clipped.
    return dict(frame=raw,sha=sha(raw),tokens=tokens(raw))
def unpack(record):
    if sha(record['frame'])!=record['sha']:raise ValueError('changed packet')
    return json.loads(record['frame'])
