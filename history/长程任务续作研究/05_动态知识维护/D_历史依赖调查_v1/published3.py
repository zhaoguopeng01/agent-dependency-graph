"""Independent public delivery check. Only read archived source ZIPs as bytes for SHA-512. No extraction or execution."""
from continue3 import *
import re
PUB=B3/'published'
checks={'parent':('org/apache/maven/maven-parent/45/maven-parent-45-source-release.zip','M144789','M144810','M144850'),
'surefire':('org/apache/maven/surefire/surefire/3.5.3/surefire-3.5.3-source-release.zip','M144363','M144370','M144390')}
def digest(u):
    with urlopen(Request(u,headers={'User-Agent':'Archive-research/1.0'}),timeout=30)as r:
        assert r.geturl()==u
        payload=r.read(30000000)
        assert len(payload)<30000000 and payload.startswith(b'PK\x03\x04')
        return payload,dict(url=u,accessed=utc(),length=len(payload),last_modified=r.headers.get('last-modified'),etag=r.headers.get('etag'))
def run(k,fetch):
    spec,old,new,d=checks[k];X=whole()
    rem={}
    for y in [old,new]:
        v=re.findall(r'\b[0-9a-f]{128}\b',X[y]['body'].lower());assert len(v)==1
        rem[y]=v[0]
    assert rem[old]!=rem[new]
    filename=PUB/spec.split('/')[-1];meta=PUB/(k+'.json')
    if not filename.exists():
        assert fetch
        urls=['https://repo.maven.apache.org/maven2/'+spec,'https://repo1.maven.org/maven2/'+spec]
        for url in urls:
            try:
                payload,source=digest(url)
            except Exception as exc:
                print(k,url,type(exc).__name__,str(exc)[:140],flush=True)
            else:
                freeze(filename,payload);record(PUB/(k+'.source.json'),source);break
        else:return False
    payload=filename.read_bytes()
    source=json.loads((PUB/(k+'.source.json')).read_bytes())
    assert len(payload)==source['length']and source['url'].endswith(spec)
    got=hashlib.sha512(payload).hexdigest()
    report=dict(event=d,actual=got,source=source,expected=rem,match=[i for i in rem if got==rem[i]])
    record(meta,report)
    print(k,len(payload),got[:12],report['match'],source['last_modified'],flush=True)
    return True
if __name__=='__main__':
    ok=[run(k,'--fetch'in sys.argv)for k in checks]
    assert all(ok)
