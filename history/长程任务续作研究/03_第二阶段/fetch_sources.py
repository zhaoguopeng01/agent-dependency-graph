"""Static public GitHub sources only. Do not execute or extract files from the archives."""
from pathlib import Path
import hashlib,json,subprocess,sys,tarfile
D=Path(__file__).resolve().parent
S=json.loads((D/'sources.json').read_text())
R=D/'sources'
R.mkdir(exist_ok=True)
def fetch(name,link,limit):
    p=R/name
    if not p.exists():
        print('GET',link,flush=True)
        data=subprocess.check_output(['/usr/bin/curl','--fail','--location','--silent','--show-error','--retry','2','--max-time','120','--max-filesize',str(limit),'--proto','=https',link])
        if len(data)>limit:raise RuntimeError('file too large')
        p.write_bytes(data)
    sha=hashlib.sha256(p.read_bytes()).hexdigest()
    print(name,p.stat().st_size,sha,flush=True)
    return p
if __name__=='__main__':
 for k,v in S['tc39'].items():
    f=fetch(k+'.tgz','https://codeload.github.com/tc39/'+k+'/tar.gz/'+v,120_000_000)
    with tarfile.open(f) as z: print('members',len(z.getmembers()),flush=True)
 if 'cw' in sys.argv:
    f=fetch('cw.tar.zst','https://raw.githubusercontent.com/OpenMOSS/ContextWeave/'+S['contextweave']+'/data/task_data.tar.zst',100_000_000)

