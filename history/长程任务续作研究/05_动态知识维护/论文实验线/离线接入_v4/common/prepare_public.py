"""Explicit single-use public downloads. Not imported during testing. No service accounts or data uploads."""
import argparse,hashlib,json,subprocess,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PIN=ROOT.parent/'准备_v3_待审/普通检索与MemFSM/05_共同检索器元数据.json'
MODEL=ROOT/'.local/models/contriever'
RANKS=ROOT/'.local/cache/bpe'
VOCAB='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
VOCAB_SHA='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
def checkfile(p,r):
    if not p.is_file() or p.is_symlink():return False
    n=p.stat().st_size
    if r.get('size',n)!=n:return False
    if 'lfs' in r:
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==r['lfs']['sha256']
    return hashlib.sha1(('blob '+str(n)).encode()+b'\0'+p.read_bytes()).hexdigest()==r['blobId']
def acquire(dest,url,record,download):
    dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if dest.exists() and not checkfile(dest,record):raise ValueError('local digest mismatch: '+dest.name)
    if not dest.exists():
        if not download:raise FileNotFoundError(str(dest))
        temp=dest.with_suffix(dest.suffix+'.part')
        if temp.is_symlink():raise ValueError('unexpected link')
        args=['/usr/bin/curl','-q','-fsSL','--proto','=https','--proto-redir','=https','--retry','2','--connect-timeout','15','--max-time','480','-o',str(temp)]
        if temp.is_file() and not checkfile(temp,record):args.extend(['-C','-'])
        if not checkfile(temp,record):subprocess.run(args+[url],check=True)
        if not checkfile(temp,record):raise ValueError('remote digest mismatch: '+dest.name)
        temp.replace(dest)
        dest.chmod(0o400)
    print(dest.name,dest.stat().st_size,'verified',flush=True)
def main(download=False):
    data=json.loads(PIN.read_bytes())
    if data['model']!='facebook/contriever-msmarco' or data['sha']!='abe8c1493371369031bcb1e02acb754cf4e162fa':raise ValueError('wrong revision')
    for entry in sorted(data['files'],key=lambda x:x['size']):
        file=entry['rfilename']
        if file.startswith('.') or file=='README.md':continue
        if Path(file).name!=file:raise ValueError('invalid model path')
        url='https://huggingface.co/'+data['model']+'/resolve/'+data['sha']+'/'+file
        acquire(MODEL/file,url,entry,download)
    acquire(RANKS/hashlib.sha1(VOCAB.encode()).hexdigest(),VOCAB,{'lfs':{'sha256':VOCAB_SHA}},download)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--download',action='store_true')
    main(ap.parse_args().download)
