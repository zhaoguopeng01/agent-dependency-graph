"""Fetch dated W3C research sources. No cookies, login or execution of returned content."""
from pathlib import Path
from datetime import datetime, timezone
import json, time, requests, re
from concurrent.futures import ThreadPoolExecutor
P=Path(__file__).resolve().parent
D=P/'raw'
spec='https://www.w3.org/TR/'
mail='https://lists.w3.org/Archives/Public/w3c-wai-gl/'
button=spec+'2021/NOTE-wai-aria-practices-1.2-20211129/examples/button/'
schedule={
    'rec21':'2018/REC-WCAG21-20180605/',
    'cr22':'2022/CR-WCAG22-20220906/',
    'jan22':'2023/CRD-WCAG22-20230125/',
    'may22':'2023/CRD-WCAG22-20230517/',
    'pr22':'2023/PR-WCAG22-20230720/',
    'sep21':'2023/REC-WCAG21-20230921/',
    'rec22':'2023/REC-WCAG22-20231005/',
}
refs={k:spec+v for k,v in schedule.items()}
refs.update(example=button+'button.html',ag0321='https://www.w3.org/2023/03/21-ag-minutes.html',msg0309=mail+'2023JanMar/0309.html',
            history21='https://www.w3.org/standards/history/WCAG21/',history22='https://www.w3.org/standards/history/WCAG22/',directory=mail)
quarters=['2022JulSep','2022OctDec','2023JanMar','2023AprJun','2023JulSep','2023OctDec']
refs.update({q:mail+q+'/' for q in quarters})
def without_diagnostics(k,b):
    # W3C diagnostics repeat raw meeting link substitutions. Never retain them.
    if k.startswith('ag'):
        b=re.sub(rb'(?is)<div class=["]?diagnostics.*?</div>',b'',b)
        b=re.sub(rb'(?i)https?://[^/" ]*zoom.us/[^\s"<>]+',b'[meeting link]',b)
    return b
def grab(kv):
    k,url=kv
    if k=='barrierbreak': return # HTTP 403. Excluded, no repeat request.
    if (D/(k+'.json')).exists():
        assert json.loads((D/(k+'.json')).read_text())['url']==url
        return
    assert re.fullmatch('[a-zA-Z0-9_.-]+',k)
    assert url.startswith(('https://www.w3.org/','https://lists.w3.org/')) or (k in ('knowbility','barrierbreak') and url==more[k])
    import hashlib
    for i in range(2):
        try:
            r=requests.get(url,timeout=(6,22),allow_redirects=False)
            if r.status_code!=200:
                print(k,r.status_code,r.headers.get('location'),flush=True)
                if r.status_code in (502,503,504) and i==0:
                    time.sleep(2)
                    continue
                return
            t=r.headers.get('content-type','')
            assert len(r.content)<5000000
            body=without_diagnostics(k,r.content)
            (D/(k+'.body')).write_bytes(body)
            (D/(k+'.json')).write_text(json.dumps(dict(
                id=k,url=url,type=t,date=r.headers.get('date'),modified=r.headers.get('last-modified'),
                fetched=datetime.now(timezone.utc).isoformat(),source_sha256=hashlib.sha256(r.content).hexdigest(),sha256=hashlib.sha256(body).hexdigest()),indent=2)+'\n')
            print(k,len(r.content),r.headers.get('last-modified'),flush=True)
            return
        except requests.RequestException as e:print(k,type(e),flush=True)
        time.sleep(1)
def run(refs):
    D.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(grab,refs.items()))
if __name__=='__main__':run(refs)
def extra():
    from bs4 import BeautifulSoup
    import datetime as dt
    x={'button_css':button+'css/button.css','button_js':button+'js/button.js',
       'core_css':button.replace('button/','')+'css/core.css',
       'app_js':button.replace('button/','')+'js/app.js',
       'examples_js':button.replace('button/','')+'js/examples.js',
       'highlight_js':button.replace('button/','')+'js/highlight.pack.js',
       'base_css':'https://www.w3.org/StyleSheets/TR/2016/base.css',
       'errata21':'https://www.w3.org/WAI/WCAG21/errata/'}
    for q in quarters:
        for a in BeautifulSoup((D/(q+'.body')).read_text(),'html.parser').select('main li a'):
            date=dt.datetime.strptime(a.find_previous('h2').text.strip(),'%A, %d %B %Y')
            if not dt.date(2022,9,6)<=date.date()<=dt.date(2023,10,5):continue
            if not re.search(r'focus|button|keyboard|proposed to recommendation|is now a published web standard',a.text,re.I):continue
            name=a['href']
            if name=='0309.html' and q=='2023JanMar':continue
            assert re.fullmatch(r'\d{4}\.html',name)
            x[q+'_'+name[:4]]=mail+q+'/'+name
    return x
if __name__=='__main__':run(extra())
# Limited supplementary minutes; not a complete crawl of every event.
agenda={d:'https://www.w3.org/2023/'+d[:2]+'/'+d[2:]+'-ag-minutes.html' for d in '0131 0207 0228 0328 0411 0418 0425 0509 0523 0711'.split()}
more={'ag'+k:v for k,v in agenda.items()}
more.update(knowbility='https://knowbility.org/blog/2023/be-a-digital-ally-continued-exploration-of-wcag-focus-appearance-and-focus-not-obscured',
    barrierbreak='https://www.barrierbreak.com/wcag-2-2-what-to-expect-as-per-january-2023-update/')
if __name__=='__main__':run(more)
