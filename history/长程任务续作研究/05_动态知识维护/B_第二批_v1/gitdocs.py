"""Read exact Git objects for pandas doc/. GitHub tarballs omit this path by export-ignore."""
import tarfile,io,gzip,hashlib,subprocess,sys
from datetime import datetime,timezone
from supplement import project_url
from collect import REG,load,save,need,sha
def collect(gitdir):
    git=['git','--git-dir='+gitdir]
    def read(*args):return subprocess.check_output(git+list(args))
    out=REG/'P1git'
    out.mkdir(exist_ok=True)
    full=[]
    for r in sorted(load(REG/'selection.json')['P1']['rows'],key=lambda x:x['v'] not in ['2.2.0','2.3.0']):
        v=r['v']
        _,rev,_=project_url('P1',r)
        stamp=int(read('show','-s','--format=%ct',rev))
        need(stamp<=datetime.fromisoformat(r['utc']).timestamp(),"future commit")
        items=[]
        for entry in read("ls-tree","-r","-z",rev,"doc/").split(b"\0"):
            if not entry:continue
            before,name=entry.decode().split('\t',1)
            mode,kind,h=before.split()
            need(kind=='blob' and mode in ('100644','100755') and name.startswith("doc/"),name)
            items.append((name,h))
        allbytes=io.BytesIO(subprocess.check_output(git+["cat-file","--batch"],
                        input=b"".join((h+"\n").encode() for _,h in items)))
        buf=io.BytesIO()
        with gzip.GzipFile(fileobj=buf,mode='wb',compresslevel=5,mtime=0) as gz,tarfile.open(fileobj=gz,mode="w|") as tf:
            for name,h in items:
                sha1,kind,size=allbytes.readline().decode().split()
                blob=allbytes.read(int(size))
                need(sha1==h==hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
                     and kind=='blob' and allbytes.read(1)==b'\n',name)
                ti=tarfile.TarInfo("pandas-"+v+"/"+name)
                ti.size=len(blob);ti.mtime=stamp
                tf.addfile(ti,io.BytesIO(blob))
        need(not allbytes.read() and len(items)>100,v)
        path=out/(v+".tar.gz")
        content=buf.getvalue()
        if path.exists():need(path.read_bytes()==content,path)
        else:
            with path.open('xb') as f:f.write(content)
        full.append(dict(v=v,commit=rev,stamp=stamp,sha=sha(content),docs=dict(items)))
        print(v,rev,len(items),len(content),flush=True)
    save(REG/'gitdocs.json',full)
if __name__=='__main__':collect(sys.argv[1])
