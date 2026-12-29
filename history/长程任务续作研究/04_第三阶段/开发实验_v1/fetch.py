"""Dated public archive acquisition, never executes upstream packages."""
from enroll import *
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
import urllib.parse, subprocess,re
RAW=ROOT/'source'
def get(url,p,maxsize=125000000):
    u=urllib.parse.urlsplit(url)
    assert u.scheme=='https' and not u.username and u.hostname in {'pretalx.com','registry.npmjs.org','pypi.org','files.pythonhosted.org'} and not '..' in u.path
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        assert read(p.with_suffix(p.suffix+'.meta'))['sha256']==sha(p.read_bytes())
        return p.read_bytes()
    try:
        b=subprocess.check_output(['curl','-q','--proto','=https','--proto-redir','=https','-fLsS','--compressed','--retry','1','--max-time','80','--max-filesize',str(maxsize),url],timeout=180)
        if not b or len(b)>maxsize:raise ValueError('invalid size')
        if p.suffix=='.json':json.loads(b)
        if p.suffix=='.html':assert b'<html' in b.lower()
        with p.open('xb') as f:f.write(b)
        put(p.with_suffix(p.suffix+'.meta'),dict(utc=utc(),url=url,sha256=sha(b),size=len(b)))
        return b
    except Exception as ex:
        with (RAW/'errors.ndjson').open('a') as f:f.write(fmt(dict(utc=utc(),url=url,error=str(ex)[:380]))+'\n')
        raise
def base(x):
    k=x['key'];s=x['slug'];p=RAW/k
    try:
        if x['src']=='pretalx':
            h=get('https://pretalx.com/'+s+'/schedule/changelog/',p/'changes.html')
            doc=BeautifulSoup(h,'html.parser')
            v=[a.get('href') for a in doc.select('a[href]') if '/schedule/v/' in a.get('href')]
            print(s,len(h),len(v),v[:1],v[-1:],flush=True)
        else:
            link=('https://registry.npmjs.org/'+s if x['src']=='npm' else 'https://pypi.org/pypi/'+s+'/json')
            b=get(link,p/'release.json');d=json.loads(b)
            data=d.get('versions') or d['releases']
            print(s,len(b),len(data),flush=True)
    except Exception as ex:
        print(s,'FAILED',str(ex)[:120],flush=True)
if __name__=='__main__':
    n=int(sys.argv[1]);m=int(sys.argv[2])
    assert order()==read(ROOT/'enrollment.json')['candidates']
    rows=[r for d,count in [('T',m),('S',n)] for r in [x for x in order() if x['domain']==d][:count]]
    with ThreadPoolExecutor(3) as pool:list(pool.map(base,rows))
