"""Public benchmark metadata. No extraction, execution or upload."""
import tarfile,zstandard as z,hashlib,collections,pathlib,json,re
def tasks():
 with tarfile.open(fileobj=z.ZstdDecompressor().stream_reader(open('sources/cw.tar.zst','rb')),mode='r|') as f:
  for m in f:
   if m.isfile() and re.fullmatch(r'tasks/[^/]+/task/subtask_\d+\.json',m.name):
    yield m.name.split('/')[1],json.load(f.extractfile(m))
if __name__=='__main__':
 C=collections.Counter();main=collections.Counter();t=collections.Counter();seen=set()
 for u,d in tasks():
  C[u]+=1;main[u]+=int(bool(d['is_mainline']))
  ch=d['reference_document_changes']
  t[type(ch).__name__]+=1
  if u not in seen and d['is_mainline']:
    seen.add(u)
    if len(seen)<=2:
     print({k:str(v)[:285] for k,v in d.items()})
     print({k:list(v)[:30] if type(v)==dict else type(v).__name__ for k,v in d.items()})
    else:print(u,d['subtask_id'],str(d['task'])[:90],str(ch)[:54])
 print(sum(C.values()),sum(main.values()),t)

