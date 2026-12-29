"""Take public source distribution snapshots as the old reference. Do not run or install anything."""
from fetch import *
from packaging.version import Version
import base64,hashlib,tarfile,io
def oldrelease(x):
    doc=read(RAW/x['key']/'release.json')
    if x['src']=='npm':
        options=[k for k in doc['versions'] if doc['time'].get(k,'9999')[:10]<=CUTS[0] and re.fullmatch(r'\d+\.\d+\.\d+',k)]
        v=max(options,key=Version)
        dist=doc['versions'][v]['dist'];url=dist['tarball']
        a,b=dist['integrity'].split('-',1)
        assert a=='sha512'
        digest=base64.b64decode(b).hex()
    else:
        sets=[(k,item) for k,files in doc['releases'].items() for item in files if item['upload_time'][:10]<=CUTS[0] and not Version(k).is_prerelease and item['packagetype']=='sdist']
        v,d=max(sets,key=lambda pair:Version(pair[0]))
        a='sha256';digest=d['digests']['sha256'];url=d['url']
    buf=get(url,RAW/x['key']/'baseline.tar.gz')
    assert hashlib.new(a,buf).hexdigest()==digest
    with tarfile.open(fileobj=io.BytesIO(buf),mode='r:gz') as t:
        print(x['key'],v,len(buf),sum(m.isfile() for m in t),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:list(pool.map(oldrelease,order()[:6]))
