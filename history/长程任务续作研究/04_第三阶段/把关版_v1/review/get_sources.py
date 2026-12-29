"""Read only public dated notices for the two approval examples. No inference."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re, subprocess, sys
from bs4 import BeautifulSoup
base = Path(__file__).resolve().parent/'sources'
mail = 'https://mailarchive.ietf.org'
news = 'https://github.blog/changelog/'
slugs = [
  '2024-03-06-github-actions-all-actions-will-run-on-node20-instead-of-node16-by-default',
  '2024-04-16-deprecation-notice-v3-of-the-artifact-actions',
  '2024-04-30-github-actions-ui-improvements',
  '2024-05-16-new-dates-for-actions-larger-runner-multi-label-deprecation',
  '2024-08-19-notice-of-upcoming-deprecations-and-breaking-changes-in-github-actions-runners',
]
def get(item):
    file, url = item
    path = base/file
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists() and path.stat().st_size: return
    blob = subprocess.check_output(['curl','-q','--proto','=https','--proto-redir','=https','--max-time','45','--retry','2','-fsSL',url])
    if b'<html' not in blob.lower(): raise ValueError(url)
    path.write_bytes(blob)
    print(file, len(blob), flush=True)
def links():
    entry='ietf/list.html'
    get((entry,mail+'/arch/browse/120all/'))
    idx=BeautifulSoup((base/entry).read_bytes(),'html.parser')
    pages = [a['href'] for a in idx.select('a[href]') if re.fullmatch(r'/arch/msg/120all/[\w-]+/',a['href'])][::-1]
    if len(pages)!=19: raise ValueError('List has changed')
    for i,url in enumerate(pages[:14],1):
        yield f'ietf/{i:02d}.html', mail+url
    for slug in slugs:
        yield 'github/'+slug[:10]+'.html', news+slug+'/'
if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(get,list(links())))
