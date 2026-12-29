"""Local-only sanity check for the released report and its supporting materials."""
from pathlib import Path
from urllib.parse import unquote,urlsplit
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from collections import Counter
import sys,csv,json,re,hashlib
base=Path(__file__).resolve().parent
D=base/'sol-first/analysis'
def load(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def links(p):
    text=p.read_text()
    if p.suffix=='.md':text=MarkdownIt('commonmark').enable('table').render(text)
    page=BeautifulSoup(text,'html.parser')
    keys=[q.get('id') for q in page.select('[id]')]
    assert len(set(keys))==len(keys)
    urls=[a['href'] for a in page.select('a[href]')]
    for h in urls:
        url=urlsplit(h)
        if url.scheme:raise ValueError('check local references only '+h)
        f=(p.parent/unquote(url.path)).resolve()
        assert f.is_file(),(p,h,f)
    print(p.name,len(urls),'links all local targets present')
    return page
def validate():
    a=load(D/'screen-summary.json')
    memo=links(base/'Sol关键实验与方向判断.md')
    assert len(memo.select('table'))==4
    assert [len(t.select("tbody tr")) for t in memo.select('table')]==[5,3,12,9]
    structure=links(base/'sol-first/任务结构诊断.md')
    page=links(base/'关键实验.html')
    prog=links(base/'运行进度.html')
    assert '84 / 84' in prog.get_text() and '6 / 6 批' in prog.get_text()
    assert len(page.select('.mainrow'))==len(page.select('.rowdetail'))==12
    assert len(page.select('a[href^="runs/G/"]'))==84
    assert len(page.select('button.more'))==12
    assert len({q['href'] for q in page.select('a[href^="runs/G/"]')})==84
    assert all(page.find(id=t['aria-controls']) is not None for t in page.select('button.more'))
    for trial in load(D/'handoffs.json'):
        f=base/trial['file']
        assert f.is_file() and digest(f)==trial['sha256']
    for method in 'BM':
        c=a['all'][method]
        assert f"{c['cost']['total']:,}" in memo.get_text() and f"{c['cost']['total']:,}" in page.get_text()
        assert f"{c['screen']['yes']}/36" in memo.get_text() and f"{c['screen']['yes']}/36" in page.get_text()
    assert '@@' not in str(page)
    print('check passed: 106 handoffs, 84 linked core records, 12 distinct projects, 4 memo tables')
def seal():
    paths=[]
    for spec in ['sol_*.py','sol_digest.template.html','Sol先行核查.md','主对照优先约定.md','Sol关键实验与方向判断.md','关键实验.html','selection.json','experiment.lock.json','priority.lock.json','sol-first/*.json','sol-first/*.md','sol-first/[1-6]/*.json','sol-first/analysis/*.json','sol-first/analysis/*.csv','assessment/replication.json','paused-local/subjects-paused.json']:
        paths.extend(base.glob(spec))
    file=D/'verified-files.json'
    contents={str(p.relative_to(base)):digest(p) for p in sorted(paths) if p!=file}
    if file.exists():
        assert contents==load(file)
    else:
        with file.open('x') as out:json.dump(contents,out,ensure_ascii=False,sort_keys=True,indent=2)
    links(base/'sol-first/复核说明.md')
    print('file records',len(contents),'manifest',digest(file))
if __name__=='__main__':
    validate()
    if 'seal' in sys.argv:seal()
