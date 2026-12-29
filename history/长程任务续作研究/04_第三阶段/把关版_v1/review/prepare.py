"""Prepare dated public source packets offline. Never invokes a model or a participant."""
import json, hashlib, re
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from get_sources import slugs, news, mail

here = Path(__file__).resolve().parent
root, base = here.parent, here/'sources'
A, B = 'A_软件', 'B_排程'
cuts = {
 A: ['2024-04-10T18:00','2024-04-25T18:00','2024-05-22T18:00','2024-09-04T18:00'],
 B: ['2024-07-21T01:00','2024-07-21T23:45','2024-07-22T23:00','2024-07-25T17:30']
}
def hexb(b): return hashlib.sha256(b).hexdigest()
def git_id(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest()
def read_html(p):
    return BeautifulSoup(p.read_text(encoding='utf-8'),'html.parser')
def at(family,t):
    d=datetime.fromisoformat(t).replace(tzinfo=timezone.utc) if len(t)<=16 else datetime.fromisoformat(t)
    assert d.tzinfo and d.utcoffset().total_seconds()==0
    return next(i for i,end in enumerate(cuts[family]) if d<=datetime.fromisoformat(end+'+00:00'))
def dump(p,s):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(s,encoding='utf-8')
def create():
    data=[]
    def save(family,where,url,raw,text,*,t=None,slot=None,tag='',blob=''):
        if t is not None:
            assert slot is None
            slot=at(family,t)
        assert slot in {0,1,2,3}
        target=root/family/str(slot)/where
        assert target.relative_to(root).as_posix() not in [x['path'] for x in data]
        dump(target,text)
        data.append(dict(case=family,slot=slot,path=target.relative_to(root).as_posix(),published_utc=t,
                     version=tag,url=url,local_source=raw.relative_to(root).as_posix(),
                     source_sha256=hexb(raw.read_bytes()),blob_sha1=blob,
                     sha256=hexb(target.read_bytes())))
    # A repository and reference snapshots. Later upstream FastAPI commits stay in the private archive.
    records={}
    for pack in sorted((base/'git').glob('*.json')):
        for x in json.loads(pack.read_text()):
            assert x['key'] not in records and git_id(x['blob'].encode())==x['sha']
            records[x['key']]=(pack,x)
    assert len(records)==21
    for key,(pack,x) in records.items():
        if key in {'actualafter','f0.112.0'}:
            dump(here/'audit'/(key+'.yml'),x['blob'])
            continue
        assert (x['repo']=='fastapi/fastapi')==(x['ref']=='0.110.1')
        loc='repo/'+x['path'] if x['repo']=='fastapi/fastapi' else 'archive/manuals/'+x['repo']+'/'+x['ref']+'/'+x['path']
        save(A,loc,x['url'],pack,x['blob'],slot=3 if x['ref']=='v4.4.0' else 0,tag=x['ref'],blob=x['sha'])
    for raw in sorted((base/'releases').glob('*artifact.json')):
        for x in json.loads(raw.read_text()):
            t=x['published_at']
            name=raw.stem
            url=x['html_url']
            assert url.startswith(f'https://github.com/actions/{name}/releases/')
            text=f"{x['name']}\n{t}\n{url}\n\n"+(x['body'] or '').replace('\r\n','\n').strip()+'\n'
            save(A,f"archive/releases/{name}/{t[:10]}_{x['tag_name']}.md",url,raw,text,t=t,tag=x['tag_name'])
    for slug in slugs:
        raw=base/'github'/(slug[:10]+'.html')
        d=read_html(raw)
        t=d.time['datetime']
        body=d.select_one('main .markdown-body')
        for a in body.select('a[href]'):
            if a.get_text() and a.get('href')!=a.get_text():
                a.replace_with(a.get_text()+' ('+a['href']+')')
        text=d.h1.get_text(strip=True)+'\n'+t+'\n'+news+slug+'/\n\n'+body.get_text().strip()+'\n'
        save(A,'archive/news/'+t[:10]+'.txt',news+slug+'/',raw,text,t=t)
    # B complete 120all stream up to the last cutoff and the standing working-group summary.
    idx=read_html(base/'ietf/list.html')
    pages=[a['href'] for a in idx.select('a[href]') if re.fullmatch(r'/arch/msg/120all/[\w-]+/',a['href'])][::-1]
    assert len(pages)==19
    urls={f'{i:02d}':mail+url for i,url in enumerate(pages[:14],1)}
    urls['coin-final']=mail+'/arch/msg/coin/unsy4B5XYWCHQOzTGbX33scAOKc/'
    for key,url in urls.items():
        raw=base/'ietf'/(key+'.html')
        d=read_html(raw)
        assert url.split('/')[-2] in str(d)
        dt=datetime.strptime(' '.join(d.select_one('#msg-date').text.split()),'%a, %d %B %Y %H:%M UTC')
        t=dt.isoformat(timespec='minutes')+'Z'
        text='\n'.join([d.title.text.strip(),d.select_one('#msg-from').text.strip(),t,url,'',d.pre.get_text().strip('\n'), ''])
        channel='coin' if key=='coin-final' else '120all'
        save(B,f'archive/{channel}/{t[:10]}_{t[11:13]}{t[14:16]}Z.txt',url,raw,text,t=t)
    data.sort(key=lambda d:d['path'])
    dump(here/'sources.json',json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    for case in (A,B):
        print(case,'real files added at each handoff',*[len([d for d in data if d['case']==case and d['slot']==j]) for j in range(4)])
if __name__=='__main__':
    create()
