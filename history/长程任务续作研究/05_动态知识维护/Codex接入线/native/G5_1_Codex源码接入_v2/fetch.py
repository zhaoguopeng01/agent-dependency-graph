"""Download only pinned public source archives. Run in fresh scratch root, no install."""
import re,subprocess,concurrent.futures,hashlib,time,os,sys
from pathlib import Path
def fetch(row):
    name,url,expected=row
    path=Path('dl')/name
    if path.exists():return
    for i in range(3):
        if i==2 and name.endswith('.crate'):
            url=url.rsplit('/',1)[0]+'/'+name.split('--')[1].split('.crate')[0]+'/download'
        out=path.with_suffix(path.suffix+'.tmp')
        r=subprocess.run(['/usr/bin/curl','-q','--proto','=https','-sSfL','--connect-timeout','10','--max-time','150','-o',str(out),url],capture_output=True,env={'HOME':str(Path('home').absolute()),'PATH':'/usr/bin:/bin'})
        if r.returncode==0 and (not expected or hashlib.sha256(out.read_bytes()).hexdigest()==expected):
            out.rename(path);return
        time.sleep(.25)
    print(name,r.returncode,r.stderr[:100],flush=True)
if __name__=='__main__':
    rows=[]
    for part,h in [('rustc','23948a0a9c162fd2952defb3fb0462c44e8fcfd1a4ab8a274a1e1bdb2cf810a3'),('cargo','685e563d94db1f003ffa5f5831439eec02569b9950b69867953c8213269c1eaf'),('rust-std','fe79d6ab5a0321de26463999d8c112b8ad3eafbcbcf822d66a2300b45dde1031')]:
        rows.append((part+'.tar.xz','https://static.rust-lang.org/dist/2026-10-15/'+part+'-1.99.1-aarch64-apple-darwin.tar.xz',h))
    lock=Path('pristine/codex-rs/Cargo.lock').read_bytes()
    for repo,rev in sorted(set(re.findall(r'git\+https://github.com/([\w./-]+)\?rev=[a-f0-9]+#([a-f0-9]{40})',lock.decode()))):
        repo=re.sub(r'\.git$','',repo)
        rows.append((rev+'.tgz','https://codeload.github.com/'+repo+'/tar.gz/'+rev,None))
    for n,v,h in re.findall(r'name = "([\w-]+)"\nversion = "([\w.+-]+)"\nsource = "registry\+https://github.com/rust-lang/crates.io-index"\nchecksum = "([a-f0-9]{64})"',lock.decode()):
        rows.append((n+'--'+v+'.crate','https://static.crates.io/crates/'+n+'/'+n+'-'+v+'.crate',h))
    print(len(rows),flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=14) as pool:list(pool.map(fetch,rows))
    print('ready',sum((Path('dl')/row[0]).is_file() for row in rows),flush=True)
