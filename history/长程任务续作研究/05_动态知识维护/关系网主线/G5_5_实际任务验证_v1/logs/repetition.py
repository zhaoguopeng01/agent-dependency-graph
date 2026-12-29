"""One copy per role of identical requested lines. Diagnostic only. Not a billing counter."""
from pathlib import Path
import json,os,sys,tiktoken
b=Path(__file__).resolve().parents[1]
os.environ['TIKTOKEN_CACHE_DIR']=str(b.parents[1]/'论文实验线/离线接入_v4/.local/cache/bpe')
tok=tiktoken.get_encoding('o200k_base').encode_ordinary
def inspect(p):
 role=json.loads((p/'input.json').read_text())['packet']
 ev=role.get('evidence') or {Path(k).stem:dict(path=k,text=v) for k,v in role['files'].items()}
 seen=set();extra=0;seen_doc=set();dup=0;lines=0;cnt=0;copies=0
 for read in map(json.loads,(p/'reads.jsonl').read_text().splitlines()):
  op,*args=read['cmd'];s=read['result']
  if op!='doc':
   if s in seen:extra+=len(tok(s));copies+=1
   seen.add(s)
   continue
  for x in args:
   key,_,span=x.partition(':')
   f=ev[key];lo,hi=map(int,span.split('-')) if span else (1,10**8)
   for n,l in enumerate((f['text'] or '').splitlines(),1):
    if not lo<=n<=hi or not l.strip():continue
    tag=(f['path'],n,l)
    lines+=1
    if tag in seen_doc:dup+=len(tok(str(n)+'|'+l+'\n'));cnt+=1
    seen_doc.add(tag)
 return dict(repeated_whole_non_doc=copies,repeat_tokens_non_doc=extra,doc_nonempty_lines=lines,doc_repeated_lines=cnt,doc_repeated_tokens=dup)
def main(n):
 out={}
 for a in ['G','R']:
  out[a]=[{p.name:inspect(p) for p in sorted((b/f'run/live/{a}/{i}').iterdir()) if (p/'input.json').exists()} for i in range(1,n+1)]
 return out
if __name__=='__main__':print(json.dumps(main(int(sys.argv[1])),indent=1))
