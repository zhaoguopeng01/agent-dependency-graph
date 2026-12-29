"""Resolve pinned, binary-only published wheels into disposable isolated directories."""
import concurrent.futures as cf
import sys,subprocess,hashlib,re,json
from pathlib import Path
from urllib.parse import urlparse
def grab(url,limit):
    r=subprocess.run(["curl","--proto","=https","-fsS","--retry","2","--max-time","90","--max-filesize",str(limit),url],capture_output=True)
    if r.returncode:raise ValueError((url,r.stderr[:200]))
    return r.stdout

spec=("numpy/1.26.3","python-dateutil/2.8.2","pytz/2023.3.post1","tzdata/2023.4",
      "six/1.16.0","openpyxl/3.1.2","et_xmlfile/1.1.0","xlsxwriter/3.1.9","pandas/2.2.0","pandas/2.3.0")
base=Path(sys.argv[1]).resolve()
if not str(base).startswith("/private/tmp/b2-pandas."):raise ValueError(base)
dest=base/"wheels"
dest.mkdir(exist_ok=True)
def one(p):
    meta=json.loads(grab("https://pypi.org/pypi/"+p+"/json",6000000))
    files=[u for u in meta["urls"] if u['packagetype']=="bdist_wheel" and not u["yanked"] and
           re.search(r"-(?:cp312-cp312-macosx_\d+_\d+_arm64|py(?:2\.py)?3-none-any)\.whl$",u['filename'])]
    item,=files
    u=urlparse(item["url"])
    if u.netloc!="files.pythonhosted.org" or u.path.split('/')[-1]!=item['filename']:raise ValueError(p)
    path=dest/item["filename"]
    raw=path.read_bytes() if path.exists() else grab(item['url'],30000000)
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=item["digests"]["sha256"] or len(raw)!=item["size"]:raise ValueError(p)
    if not path.exists():
        with path.open("xb") as f:f.write(raw)
    print(p,item['filename'],flush=True)
    return dict(req=p,filename=item["filename"],url=item["url"],sha256=digest,utc=item["upload_time_iso_8601"])
with cf.ThreadPoolExecutor(4) as pool:
    payload=list(pool.map(one,spec))
out=Path(__file__).parent/'wheels.json'
dat=json.dumps(payload,indent=2)+'\n'
if not out.exists():out.write_text(dat)
if out.read_text()!=dat:raise ValueError("环境清单已变化")
for v in ["2.2.0","2.3.0"]:
    sub=base/("env"+v)
    if not sub.exists():
        subprocess.run(["python3.12","-I","-m","venv",str(sub)],check=True)
    subprocess.run([str(sub/"bin/python"),"-I","-m","pip","--isolated","install","--quiet","--no-index",
                  "--only-binary=:all:","--no-deps",*[str(dest/a["filename"]) for a in payload
                  if not a['req'].startswith("pandas/") or a["req"]=="pandas/"+v]],check=True)
    subprocess.run([str(sub/"bin/python"),"-I","-m","pip","--isolated","check"],check=True)
