"""Offline lab utilities. No network runtime and no external agent clients."""
from pathlib import Path
from contextlib import contextmanager
import os,sys,hashlib,json,tempfile,time,math
ROOT=Path(__file__).resolve().parents[1]
def require(flag,note):
    if not flag:raise ValueError(str(note))
def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(obj):
    b=obj if isinstance(obj,bytes) else (obj if isinstance(obj,str) else canonical(obj)).encode()
    return hashlib.sha256(b).hexdigest()
def writejson(path,data):
    target=Path(path)
    target.parent.mkdir(exist_ok=True,mode=0o700,parents=True)
    b=json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n'
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,delete=False) as f:
        f.write(b);f.flush();os.fsync(f.fileno())
    os.replace(f.name,target)
def readjson(path):
    return json.loads(Path(path).read_bytes())
def enforce():
    require(sys.flags.isolated and sys.dont_write_bytecode and __debug__, 'run isolated with -I -B')
    os.umask(0o077)
    for key in list(os.environ):
        if any(k in key.upper() for k in ('API_KEY','HF_TOKEN','HUGGING_FACE_HUB_TOKEN','OPENAI_','AZURE_','ANTHROPIC_')):os.environ.pop(key,None)
    base=ROOT/'.local'
    for name,sub in {'HOME':'home','XDG_CACHE_HOME':'cache','HF_HOME':'cache/hf','TORCH_HOME':'cache/torch','TIKTOKEN_CACHE_DIR':'cache/bpe','TMPDIR':'tmp'}.items():
        p=base/sub;p.mkdir(parents=True,exist_ok=True);os.environ[name]=str(p)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_TELEMETRY='1',DO_NOT_TRACK='1')
    tempfile.tempdir=str(base/'tmp')
    def audit(event,arguments):
        if event in {'socket.connect','socket.bind','socket.getaddrinfo','socket.sendto','socket.gethostbyname','socket.gethostbyaddr'}:
            raise PermissionError('external IO disabled in offline checks')
    sys.addaudithook(audit)
def timing():
    return time.perf_counter_ns()
def elapsed(start):
    return round((timing()-start)/1e6,3)
def count_words():
    import tiktoken
    enc=tiktoken.get_encoding('o200k_base')
    return lambda s: len(enc.encode_ordinary(s))
def metrics(data,output=None):
    dest=Path(output) if output else None
    if dest:writejson(dest,data)
    return data
