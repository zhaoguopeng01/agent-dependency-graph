"""Fetch read-only full GitHub source archives to restore docs missing in sdists.
 P1 uses git revisions inside the official sdist. P3 uses the upstream release tags.
 No extraction or execution. Check code agreement and archive time before inclusion."""
from collect import HERE,REG,load,save,sha,need
import tarfile,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone

def project_url(p,row):
    if p=="P1":
        with tarfile.open(REG/p/row["name"]) as t:
            blob=t.extractfile(f"pandas-{row['v']}/_version_meson.py").read()
            rev=re.search(rb'''__git_version__\s*=\s*["']([0-9a-f]{40})["']''',blob)[1].decode()
        return ("pandas-dev/pandas",rev,"doc/")
    need(p=="P3",p)
    return ("pydantic/pydantic","refs/tags/v"+row["v"],"docs/")

def read_archive(path,base):
    with tarfile.open(path) as t:
        stamp=0;py={};docs=0
        for m in t:
            if m.isfile():
                p=m.name.split('/',1)[1]
                stamp=max(stamp,m.mtime)
                if p.startswith(base+'/') and p.endswith('.py'):py[p]=sha(t.extractfile(m).read())
                if p.startswith('doc/' if base=='pandas' else 'docs/'):docs+=1
        return py,stamp,docs,t.pax_headers.get("comment")
def one(p,row,download):
    repo,rev,docs=project_url(p,row)
    uri=f"https://codeload.github.com/{repo}/tar.gz/{rev}"
    archive=REG/(p+"docs")/(row['v']+'.tar.gz')
    archive.parent.mkdir(exist_ok=True)
    if not archive.exists() and download:
        r=subprocess.run(["curl","--proto","=https","-fsS","--retry","2","--max-time","120","--max-filesize","55000000",uri],capture_output=True)
        need(r.returncode==0,(uri,r.stderr[:180]))
        need(r.stdout[:2]==b'\x1f\x8b',uri)
        with archive.open("xb") as f:f.write(r.stdout)
    base='pandas' if p=="P1" else 'pydantic'
    code,_,_,_=read_archive(REG/p/row['name'],base)
    other,t,nd,c=read_archive(archive,base)
    shared=code.keys()&other.keys()
    unequal=sorted(k for k in shared if code[k]!=other[k])
    dt=datetime.fromtimestamp(t,timezone.utc)
    out=dict(v=row['v'],url=uri,commit=c,sha=sha(archive.read_bytes()),files=nd,scope=docs,
        git_stamp=dt.isoformat(),matched_py=len(shared)-len(unequal),different=unequal,sdist_py=len(code))
    print(p,row["v"],len(shared),len(unequal),nd,c,dt.isoformat(),flush=True)
    # GitHub respects pandas export-ignore for docs and substitutes its version file.
    need(len(shared)==len(code) and len(shared)>0 and
         ((p=="P1" and nd==0 and unequal==["pandas/_version.py"]) or
          (p=="P3" and nd>0 and not unequal)),
         (uri,unequal[:6],len(code)))
    need(dt<=datetime.fromisoformat(row["utc"]) and t>0,(uri,"date"))
    need(re.fullmatch('[a-f0-9]{40}',c or "") and (p!="P1" or c==rev),(uri,c,"commit"))
    return out

if __name__=="__main__":
    z=load(REG/"selection.json")
    todo=[(p,r) for p in ('P1','P3') for r in z[p]['rows']]
    results={};issues=[]
    with ThreadPoolExecutor(4) as pool:
        future={pool.submit(one,p,r,sys.argv[1:]==['download']):(p,r['v']) for p,r in todo}
        for h in as_completed(future):
            key=future[h]
            try:results[key]=h.result()
            except Exception as e:
                issues.append([key,str(e)]);print("核查",key,str(e)[:230],flush=True)
    if issues:sys.exit(1)
    save(REG/'supplement.json',{p:[results[p,r['v']]for r in z[p]['rows']] for p in ('P1','P3')})
