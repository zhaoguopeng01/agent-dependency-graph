"""Verify offline material preparation, fixtures, local links and the final package hashes."""
from pathlib import Path
import json,hashlib,re
from urllib.parse import unquote,urlsplit
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from collections import Counter
from packet import audit,root,here,hexb
from selftest import run
from prepare import A,B
files=[f for f in sorted(root.rglob('*')) if f.is_file() and f.name not in {'.DS_Store','manifest.sha256'} and '__pycache__' not in f.parts]
assert audit()==json.loads((here/'packet_checks.json').read_text())
assert run()==json.loads((here/'selftest.json').read_text())
assert Counter(x['observed'] for x in run())=={'slice_ok':10,'blocked':14,'manual':5}
md=MarkdownIt('commonmark',{'html':False}).enable('table')
nlinks=0
html=root/'把关.html'
for path in [html,*sorted(root.glob('*.md'))]:
    d=BeautifulSoup(path.read_text() if path==html else md.render(path.read_text()),'html.parser')
    if path==html:
        assert len(d.select('button'))==8 and len(d.select('.panel'))==8
        assert len(d.select('article'))==5 and len(d.select('table'))>=8
        assert len(d.select('.case'))==2 and len(d.select('.panel:not([hidden])'))==2
        assert all(d.select_one('#'+s['aria-controls']) for s in d.select('button'))
        assert '§' not in path.read_text()
        for k in (A,B):
            for i in range(4):
                assert (root/k/str(i)/'委托.md').read_text().split('\n\n')[0] in d.get_text()
    for a in d.select('a[href]'):
        link=urlsplit(a['href'])
        if link.scheme=='https':continue
        assert not link.scheme
        if not link.path:
            assert link.fragment and d.find(id=link.fragment)
        else:
            p=(root/unquote(link.path)).resolve()
            assert p.is_relative_to(root) and (p.is_file() or p==here/'manifest.sha256'),(path.name,p)
        nlinks+=1
def line(rel,no,fragment):
    assert fragment in (root/rel).read_text().splitlines()[no-1],(rel,no,fragment)
line(A+'/0/repo/.github/workflows/test.yml',87,'COVERAGE_FILE')
line(A+'/0/repo/pyproject.toml',127,'parallel = true')
line(A+'/1/archive/news/2024-04-16.txt',5,'January 30th, 2025')
line(A+'/3/archive/news/2024-08-19.txt',7,'September 2nd, 2024')
line(A+'/3/archive/manuals/actions/upload-artifact/v4.4.0/action.yml',47,'false')
line(A+'/0/archive/manuals/actions/upload-artifact/v4.3.1/docs/MIGRATION.md',84,'last writer wins')
for num,match in [(22,'Hackathon'),(24,'Hot RFC'),(31,'alldispatch'),(37,'irtfopen'),(79,'artarea'),(105,'Plenary'),(118,'Host Speaker'),(133,'saag'),(160,'coinrg')]:
    line(B+'/0/archive/coin/2024-07-03_2146Z.txt',num,match)
line(B+'/1/archive/120all/2024-07-21_2244Z.txt',10,'Plaza B')
line(B+'/1/archive/120all/2024-07-21_2303Z.txt',12,'Georgia B')
for num,match in [(14,'ARTAREA'),(15,'COINRG'),(22,'Dover'),(27,'Georgia B')]:
    line(B+'/2/archive/120all/2024-07-22_2029Z.txt',num,match)
line(B+'/3/archive/120all/2024-07-25_1650Z.txt',12,'Georgia B')
line('review/audit/smokeshow.yml',33,'coverage-html')
assert len(files)==len(set(f.relative_to(root).as_posix().casefold() for f in files))
manifest=''.join(f'{hexb(f.read_bytes())}  {f.relative_to(root).as_posix()}\n' for f in files)
p=here/'manifest.sha256'
if p.exists():assert manifest==p.read_text(),'approval snapshot changed'
else:p.write_text(manifest)
print('Verified',len(files),'files',nlinks,'local references, 8 handoff states, 29 author-written fixtures, 23 factual locations')
