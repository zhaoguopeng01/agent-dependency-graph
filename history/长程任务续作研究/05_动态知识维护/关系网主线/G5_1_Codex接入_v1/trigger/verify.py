"""Offline consistency and citation check. Does not contact upstream."""
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
def read(name):
    return json.loads((HERE/(name+'.json')).read_bytes())

tag=read('tag')
projects=read('index')
assert tag['tag']=='rust-v0.179.0'
assert tag['commit']==projects[0]['rev']=='def35dcf1e9d26e96d542cbe87d9db15d088cb6b'
assert projects[1]['rev']=='17a8f1593e172e26b36cea15e2b30fb9536c93f5'
assert tag['tag_sha']=='d87013953bd3d917a546894a1c92ad5926d7f200'
files={}
for scan in ('static','detail','boundaries','shell'):
    for name,data in read(scan).items():
        project=projects[int(not name.startswith('codex-rs/'))]
        assert re.fullmatch('[0-9a-f]{40}',project['files'][name])
        assert re.fullmatch('[0-9a-f]{64}',data['sha256'])
        assert data['url']=='https://raw.githubusercontent.com/'+project['project']+'/'+project['rev']+'/'+name
        assert all(1<=line<=data['lines'] for line in data['hits'])
        key='https://github.com/'+project['project']+'/blob/'+project['rev']+'/'+name
        d=(data['sha256'], data['lines'])
        assert files.setdefault(key,d)==d
report=(HERE/'00_触发与运行路径.md').read_text()
links=re.findall(r'\((https://github.com/[^()]+?/blob/[^()#]+)#L(\d+)(?:-L(\d+))?\)',report)
assert len(links)>=25 and len(links)==report.count('/blob/')
for uri,first,last in links:
    assert 1<=int(first)<=int(last or first)<=files[uri][1],uri
print('PASS | pinned projects',len(projects),'| public files',len(files),'| source citations',len(links))
