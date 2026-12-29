"""Verify all public input blobs. Opt-in retrieval only for missing public files.
One approved origin, fixed commits, strict hash matching, no unsafe archive extraction.
TC39 notes omits meeting files from the GitHub tarball. Retrieve individual blobs instead.
"""
from pathlib import Path,PurePosixPath
from urllib.parse import quote
import argparse,hashlib,subprocess,json,re,os
D=Path(__file__).resolve().parent
load=lambda n:json.loads((D/n).read_text())
PINS=load('sources.json')
def items(include_cw=True):
 for repo,name,digest,size in load('tc39_files.json'):
    assert repo in ('tc39/agendas','tc39/notes')
    short=repo.split('/')[1]
    yield repo,PINS['tc39'][short],name,short+'/'+name,digest,size
 for z in load('registry_files.json'):
    yield 'tc39/proposals',PINS['tc39']['proposals'],z['path'],'proposals/'+z['path'],z['sha'],z['size']
 if include_cw:
    yield 'OpenMOSS/ContextWeave',PINS['contextweave'],'data/task_data.tar.zst','cw.tar.zst','ffff347e26904310eb7212a4c012450ff3e8de19',27426674
def verify(data,n,s,member):
 assert len(data)==n,member
 assert hashlib.sha1(('blob '+str(n)+'\x00').encode()+data).hexdigest()==s,member
 if member=='cw.tar.zst':assert hashlib.sha256(data).hexdigest()=='272d0a13f547f07d6f930c7cb7af2942ebd1669ec3d2a2c15f99efe47f49ea58'
def run(download=False,include_cw=True):
 count=size=0
 for repo,pin,path,member,digest,n in items(include_cw):
    assert re.fullmatch('[0-9a-f]{40}',pin) and re.fullmatch('[0-9a-f]{40}',digest) and 0<n<=28_000_000
    assert repo in ('tc39/notes','tc39/agendas','tc39/proposals','OpenMOSS/ContextWeave')
    assert not PurePosixPath(member).is_absolute() and '..' not in PurePosixPath(member).parts
    p=D/'sources'/member
    assert p.resolve().is_relative_to((D/'sources').resolve())
    if not p.exists() and download:
        link='https://raw.githubusercontent.com/'+repo+'/'+pin+'/'+quote(path)
        data=subprocess.check_output(['/usr/bin/curl','--fail','--silent','--show-error','--max-time','90','--proto','=https','--max-filesize',str(n),'--retry','2',link])
        verify(data,n,digest,member)
        p.parent.mkdir(exist_ok=True,parents=True)
        with p.open('xb') as f:f.write(data)
    verify(p.read_bytes(),n,digest,member);count+=1;size+=n
 print('Verified public blobs:',count,'bytes',size)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('assertions must be enabled')
 parser=argparse.ArgumentParser()
 parser.add_argument('--download-missing',action='store_true')
 parser.add_argument('--skip-cw',action='store_true')
 args=parser.parse_args()
 run(args.download_missing,not args.skip_cw)

