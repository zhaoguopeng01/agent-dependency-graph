"""Public synthetic enterprise benchmark. Verify immutable LFS object before any parsing."""
import hashlib,subprocess,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent
PIN='69916e31c68aa5963c00248fd7f0bc12d04fd235'
HF='https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench/resolve/'
FILES={'questions':(408737,'e25066f4eff3843dd0f3df0d1348113471e072e75007ffe390a0aa83f2a80af2'),
       'documents':(1409893131,'6b0747bf160af9427b12101537d53056ac592ada9831c1a98ae01fa50a8d2a9f')}
def checksum(f):
 with f.open('rb')as s:return hashlib.file_digest(s,'sha256').hexdigest()
def fetch(name,download=False):
 assert __debug__
 n,sha=FILES[name]
 path=D/'assets'/(name+'.parquet');path.parent.mkdir(exist_ok=True)
 tmp=path.with_suffix('.part')
 if not path.exists() and download:
    link=HF+PIN+'/data/'+name+'/test.parquet'
    cmd=['/usr/bin/curl','--fail','--silent','--show-error','--location','--max-time','900','--connect-timeout','30','--max-redirs','6','--proto','=https','--proto-redir','=https','--max-filesize',str(n),'--retry','2','--continue-at','-','--output',str(tmp),link]
    if not tmp.exists() or tmp.stat().st_size<n:subprocess.run(cmd,check=True)
    assert tmp.stat().st_size==n and checksum(tmp)==sha,tmp
    tmp.rename(path)
 assert path.stat().st_size==n and checksum(path)==sha,path
 print(name,n,sha)
 return path
if __name__=='__main__':fetch(sys.argv[1],download='--download'in sys.argv)

