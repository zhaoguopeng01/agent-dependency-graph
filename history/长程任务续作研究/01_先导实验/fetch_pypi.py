"""Cache only public metadata. No distribution file is downloaded or executed."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json, subprocess, hashlib
D=Path(__file__).resolve().parent/'data'
PROJECTS='black pytest mypy sphinx ipython pillow matplotlib django httpx ruff numpy pip hatch virtualenv pydantic rich'.split()
def get(name):
    target=D/('pypi_'+name+'.json')
    if not target.exists():
        data=subprocess.check_output(['curl','-fLSs','--max-time','100','--retry','1',f'https://pypi.org/pypi/{name}/json'])
        assert json.loads(data)['info']['name'].lower()==name
        target.write_bytes(data)
    d=json.loads(target.read_bytes())
    return name,len(d['releases']),hashlib.sha256(target.read_bytes()).hexdigest()[:12]
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=3) as pool:
        for r in pool.map(get,PROJECTS): print(*r,flush=True)
