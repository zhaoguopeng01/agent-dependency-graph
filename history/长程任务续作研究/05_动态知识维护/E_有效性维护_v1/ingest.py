from pathlib import Path
import tarfile,json,re,collections,datetime,hashlib
P=Path(__file__).resolve().parent
def h(b):return hashlib.sha256(b).hexdigest()
def seal(f,b):
 f=P/f
 if f.exists():assert f.read_bytes()==b,f
 else:f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
def dump(f,o):seal(f,(json.dumps(o,sort_keys=True,ensure_ascii=False,indent=1)+'\n').encode())
def get(f):return json.loads((P/f).read_bytes())
def fmt(o):return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def stamp(n):return datetime.datetime.fromtimestamp(n/1000,datetime.timezone.utc).isoformat(timespec="milliseconds").replace('+00:00','Z')
def clean(s):return re.sub(r'[\w.+-]+@[\w.-]+\.\w+','[email]',s)
def main():
 file=P/'raw/gcn.tar.gz';entries=[];att={};keys=collections.Counter()
 with tarfile.open(file,'r:gz') as t:
  for obj in t:
   if not obj.isfile() or not re.search(r'/\d+\.json$',obj.name):continue
   b=t.extractfile(obj).read();z=json.loads(b)
   dt=stamp(int(z['createdOn']))
   if not '2024-01-01'<=dt<'2024-08-01':continue
   k=str(z['circularId']);keys.update(z.keys())
   assert k not in att
   att[k]={'file':obj.name,'sha256':h(b),'fields':sorted(z)}
   entries.append(dict(id=k,utc=dt,title=clean(z['subject']),body=clean(z['body'])))
 entries.sort(key=lambda x:(x['utc'],int(x['id'])))
 print(len(entries),entries[0]['id'],entries[-1]['id'],keys)
 dump('data/origins.json',{'url':'https://gcn.nasa.gov/circulars/archive.json.tar.gz','archive':h(file.read_bytes()),'sources':att})
 dump('data/stream.json',entries)
if __name__=='__main__':main()
