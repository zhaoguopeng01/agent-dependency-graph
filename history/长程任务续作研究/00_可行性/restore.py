"""Optional reconstruction of the exact public inputs from the frozen manifest. No model calls."""
import hashlib
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from audit import DATA, ROOT, REV, REPO, verify_inputs

def fetch(url):
    with urlopen(url, timeout=90) as response:
        return response.read()

def main():
    manifest = json.loads((ROOT/'inputs.lock.json').read_text())
    assert manifest['revision']==REV and manifest['repo']==REPO
    DATA.mkdir(exist_ok=True)
    meta = DATA/'repo.json'
    if not meta.exists():
        content = fetch(f'https://huggingface.co/api/datasets/{REPO}/revision/{REV}')
        assert json.loads(content)['sha']==REV
        meta.write_bytes(content)
    for name,expected in manifest['sha256'].items():
        dest = DATA / Path(name).name
        if dest.exists():
            assert hashlib.sha256(dest.read_bytes()).hexdigest()==expected, dest
            continue
        contents=fetch(f'https://huggingface.co/datasets/{REPO}/resolve/{REV}/{quote(name)}')
        assert hashlib.sha256(contents).hexdigest()==expected, name
        with dest.open('xb') as output:
            output.write(contents)
    verify_inputs()
    print('Verified',len(manifest['sha256']),'pinned files')

if __name__=='__main__':
    main()
