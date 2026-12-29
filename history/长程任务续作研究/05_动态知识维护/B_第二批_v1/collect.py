"""Reconstruct public sdist windows. Do not execute or extract anything."""
import hashlib,json,sys,re,os,subprocess,time,tarfile
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
REG=HERE/'data'
MAP={"P1":"pandas","P2":"pillow","P3":"pydantic"}
def sha(x):return hashlib.sha256(x).hexdigest()
def load(p):return json.loads(p.read_bytes())
def need(b,x):
    if not b:raise ValueError(x)
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(data,sort_keys=True,ensure_ascii=False,indent=1)+"\n").encode()
    if p.exists():need(p.read_bytes()==raw,p)
    else:
        with p.open('xb') as f:f.write(raw)
def roster():
    final={}
    for label,name in MAP.items():
        src=REG/f"{name}.json"
        a=load(src)
        need(a['info']['name'].lower()==name,name)
        allrows=[]
        for v,files in a['releases'].items():
            if not re.fullmatch(r"\d+\.\d+\.\d+",v):continue
            for f in files:
                if f['packagetype']!='sdist':continue
                allrows.append({'v':v,'utc':f['upload_time_iso_8601'],'name':f['filename'],
                'bytes':f['size'],'url':f['url'],'sha':f['digests']['sha256'],'yanked':f['yanked']})
        allrows.sort(key=lambda r:r['utc'])
        points=[r for r in allrows if r['v'].endswith('.0') and not r['yanked']]
        j=next(i for i,r in enumerate(points) if r['utc']>="2024-01-01")
        a,b,c=points[j-1:j+2]
        body=[r for r in allrows if a['utc']<=r['utc']<=c['utc']]
        need(len(body)==len({r['v'] for r in body}),(label,'non-unique sdist'))
        for r in body:
            u=urlparse(r['url'])
            need(u.scheme=='https' and u.netloc=='files.pythonhosted.org' and
                 re.fullmatch(re.escape(name)+r'-'+re.escape(r['v'])+r'\.tar\.gz',r['name'],re.I) and
                 u.path.split('/')[-1]==r['name'] and 0<r['bytes']<=80000000 and
                 re.fullmatch('[0-9a-f]{64}',r['sha']) and not r['yanked'],r['v'])
            r['stage']=1 if r['utc']<=b['utc'] else 2
        final[label]=dict(package=name,window=[b['v'],c['v']],time=[b['utc'],c['utc']],rows=body,
            registry_sha=sha(src.read_bytes()),registry=f'https://pypi.org/pypi/{name}/json')
    return final
def fetch(pair):
    p,r=pair
    dest=REG/p/r['name']
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        data=subprocess.run(["curl","--proto","=https","--fail","--silent","--show-error","--retry","2",
              "--max-time","120","--max-filesize",str(r['bytes']),r["url"]],capture_output=True)
        need(data.returncode==0,(p,r['name'],data.stderr[:260]))
        raw=data.stdout
        need(len(raw)==r['bytes'] and sha(raw)==r['sha'],dest)
        with dest.open("xb") as f:f.write(raw)
    need(dest.stat().st_size==r['bytes'] and sha(dest.read_bytes())==r['sha'],dest)
    print(p,r['v'],r['bytes'],'ok',flush=True)
if __name__=="__main__":
    now=roster()
    save(REG/'selection.json',now)
    for k,s in now.items():print(k,s['window'],len(s['rows']),sum(a['bytes'] for a in s['rows']),flush=True)
    if sys.argv[1:]==['download']:
        with ThreadPoolExecutor(4) as pool:
            works=[pool.submit(fetch,(p,r)) for p,a in now.items() for r in a["rows"]]
            for h in works:h.result()
