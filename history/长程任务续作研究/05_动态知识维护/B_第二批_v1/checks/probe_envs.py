"""Optional diagnostic only. Fetch fixed PyPI binary wheels, install in fresh isolated venvs.
Usage: python3 -I -B checks/probe_envs.py /private/tmp/b2-probe.XXXX
Never install into the experiment client or a system environment.
"""
import concurrent.futures as cf
import sys,subprocess,hashlib,re,json
from pathlib import Path
from urllib.parse import urlparse
import os
def fetch(url,size):
    data=subprocess.run(["curl","--proto","=https","-fsS","--retry","2","--max-time","90","--max-filesize",str(size),url],check=True,capture_output=True)
    return data.stdout

base=Path(sys.argv[1]).resolve()
if not (base.parent==Path("/private/tmp") and base.name.startswith("b2-probe.") and base.is_dir()
        and base.stat().st_uid==os.getuid() and (base.stat().st_mode & 0o077)==0):
    raise ValueError("use mktemp -d /private/tmp/b2-probe.XXXXXXXX")
packages={ver:["Pillow/"+ver] for ver in ("10.2.0","10.3.0")}
for ver,core in (("2.6.0","2.16.1"),("2.6.2","2.16.3"),("2.7.0","2.18.1")):
    packages[ver]=["pydantic/"+ver,"pydantic-core/"+core,"typing-extensions/4.9.0","annotated-types/0.6.0"]
wheels=base/"download"
wheels.mkdir(exist_ok=True)
dest=Path(__file__).resolve().parent/"probe_wheels.json"
old=json.loads(dest.read_bytes()) if dest.is_file() else {}
def download(name):
    if name in old:
        item=old[name]
    else:
        meta=json.loads(fetch("https://pypi.org/pypi/"+name+"/json",6000000))
        matches=[u for u in meta["urls"] if u['packagetype']=="bdist_wheel" and not u["yanked"] and
          re.search(r"-(?:cp312-cp312-macosx_\d+_\d+_arm64|py(?:2\.py)?3-none-any)\.whl$",u['filename'])]
        src,=matches
        item=dict(name=name,url=src["url"],filename=src["filename"],sha256=src["digests"]["sha256"],
                  size=src["size"],utc=src["upload_time_iso_8601"])
    u=urlparse(item["url"])
    if u.scheme!="https" or u.netloc!="files.pythonhosted.org" or u.path.split('/')[-1]!=item['filename'] or not re.fullmatch(r"[\w.-]+\.whl",item["filename"]):
        raise ValueError(name)
    path=wheels/item['filename']
    raw=path.read_bytes() if path.is_file() else fetch(item["url"],15000000)
    if hashlib.sha256(raw).hexdigest()!=item["sha256"] or len(raw)!=item["size"]:raise ValueError(name)
    if not path.exists():
        with path.open("xb") as f:f.write(raw)
    return item
with cf.ThreadPoolExecutor(3) as pool:
    found={r["name"]:r for r in pool.map(download,sorted(set(x for xs in packages.values() for x in xs)))}
if not dest.exists():
    with dest.open('x') as f:f.write(json.dumps(found,indent=1,sort_keys=True)+"\n")
if json.loads(dest.read_bytes())!=found:raise ValueError("wheel manifest mismatch")
for ver,subset in packages.items():
    sub=base/ver
    if not sub.exists():subprocess.run(["python3.12","-I","-B","-m","venv",str(sub)],check=True)
    python=str(sub/"bin/python")
    cmd=[python,"-I","-B","-m","pip","--disable-pip-version-check","--isolated"]
    subprocess.run([*cmd,"install","--quiet","--no-index","--only-binary=:all:","--no-deps",
                    *[str(wheels/found[k]["filename"]) for k in subset]],check=True)
    subprocess.run([*cmd,"check"],check=True)
    print(ver,subset,flush=True)
