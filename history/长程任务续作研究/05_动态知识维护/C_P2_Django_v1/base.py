"""One frozen interface to the P1 supplier and the author memory package."""
import os,sys,hashlib,json,threading,contextlib,io,copy,time,dataclasses,resource,random,re
from pathlib import Path
P=Path(__file__).resolve().parent
sys.path[:0]=[str(P/'vendor'),str(P.parent/'C_P1c_执行_v1'),'/private/tmp/p2_django_meter313_1219']
from g3 import m,g,obj,arr,txt,network,reference,active_ids
import statemem as sm
from statemem.encoder import _parse_json,_render_turn
import tiktoken
os.environ['TIKTOKEN_CACHE_DIR']=str(P/'meter_cache')
enc=tiktoken.get_encoding('o200k_base')
def count(s):return len(enc.encode_ordinary(s if isinstance(s,str) else g.fmt(s)))
def sha(p):return g.sha(p.read_bytes())
def ident():
    assert g.identity()==g.read(P.parent/'C_P1c_执行_v1/lock.json')['settings']['model']
    return g.identity()
def call(folder,prompt,schema,live,bills):
    used=(folder/'usage.json').exists()
    r,b=g.isolated(prompt,schema,folder,not live or used)
    bills.append(dict(part=folder.name,**b))
    return r
class Invalid(Exception):pass
def parsed(raw):
    d=_parse_json(raw,'{','}',{})
    if not isinstance(d,dict) or not ('add' in d or 'supersede' in d):raise Invalid('malformed encoder output')
    return d
def readout(home):
    return g.read(home/'try1/answer.json')['raw']['choices'][0]['message']['content']
def stable(p,obj,live):
    if live and not p.exists():g.put(p,obj)
    assert g.read(p)==json.loads(g.fmt(obj)),p
def flush(mem):
    buf=io.StringIO()
    with contextlib.redirect_stderr(buf):mem.flush()
    if buf.getvalue():raise Invalid(buf.getvalue()[:350])
def verify_vendor():
    print(ident(),sm.__file__,tiktoken.__version__,flush=True)
if __name__=='__main__':verify_vendor()
