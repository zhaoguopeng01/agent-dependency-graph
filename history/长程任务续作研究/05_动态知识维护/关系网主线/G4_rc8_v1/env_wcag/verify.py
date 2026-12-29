"""Rebuild or audit the step-0 local W3C screening material. No model or network calls."""
import datetime as dt, sys, json, hashlib, re, os
from pathlib import Path
from collections import Counter
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup
import fetch
P=fetch.P
D=fetch.D
A=P/'readable'
sys.path.append('/private/tmp/p2_django_meter313_1219')
os.environ['TIKTOKEN_CACHE_DIR']=str(P.parents[2]/'C_P2_Django_v1/meter_cache')
import tiktoken
enc=tiktoken.get_encoding('o200k_base')
TOK=lambda s:len(enc.encode_ordinary(s))
H=lambda b:hashlib.sha256(b).hexdigest()
W=['2023-01-25','2023-03-21','2023-05-19','2023-07-20','2023-10-05']
F=['2023-01-25','2023-03-21','2023-05-17','2023-07-20','2023-10-05']
BUILD=sys.argv[1:]==['--build']
def store(p,o):
    data=(json.dumps(o,ensure_ascii=False,indent=2)+'\n').encode()
    if BUILD and not p.exists():p.write_bytes(data)
    assert p.read_bytes()==data,p
    return H(data)
def source(k):
    j=json.loads((D/(k+'.json')).read_text())
    b=(D/(k+'.body')).read_bytes()
    assert H(b)==j['sha256'] and j['id']==k
    if not k.startswith('ag'):assert j['source_sha256']==j['sha256']
    if k.startswith('ag'):assert b'zoom.us/' not in b and b'class=diagnostics' not in b
    return b,j
def sortday(j):
    return parsedate_to_datetime(j['modified']).astimezone(dt.timezone.utc).date().isoformat()
def fmt(tag):
    return ' '.join(tag.get_text(' ',strip=True).replace('\u200b','').split())
def clean(txt):
    txt=re.sub(r'(?i)[\w.+-]+@[\w.-]+\.[\w.-]+','[email]',txt)
    txt=re.sub(r'(?i)(?:https?://)?[\w.-]*zoom.us/[^\s<>]+|//j/\?pwd=//','[meeting link]',txt)
    txt=re.sub(r'(?i)(?:https?://)?[\w.-]+/[^\s<>]*[?&](?:token|pwd|auth|signature|resourcekey)=[^\s<>]*','[private link]',txt)
    return re.sub(r'(?<!\d)\+?\d[ ()\d.\-]{8,}\d(?!\d)',lambda m:'[phone]' if len(re.sub(r'\D','',m[0]))>=10 else m[0],txt)
def rulebook(d):
    # Keep nested content and original section order; indexes and template links excluded.
    for junk in d.select('nav,.doclinks,.self-link,.permalink,script,style'):
        junk.decompose()
    # A new heading or section establishes its own anchor. First-level non-section
    # nodes are kept at the enclosing anchor. Avoid any synthesized SC descriptions.
    pages=[]
    def emit(sec):
        frag=[]
        def flush():
            text=' '.join(x for x in frag if x)
            if text:pages.append((sec.get('id'),text))
            frag.clear()
        for node in sec.find_all(recursive=False):
            if node.name=='section':
                flush()
                emit(node)
            else:frag.append(fmt(node))
        flush()
    for sec in d.select('body > section'):emit(sec)
    return pages
def record(k):
    b,j=source(k)
    visible=None
    if k in fetch.schedule:
        kind='standard'
        d=BeautifulSoup(b.decode(),'html.parser')
        title=' '.join(fmt(x) for x in d.select('body > .head h1,body > .head h2,#w3c-state'))
        pub=dt.datetime.strptime(fetch.schedule[k][-9:-1],'%Y%m%d').date()
        assert pub.strftime('%d %B %Y') in title
        pub=pub.isoformat()
        avail=max(pub,sortday(j))
        pages=rulebook(d)
        criteria=[t for a,t in pages if t.startswith('Success Criterion ')]
        assert len(criteria)==(78 if k.endswith('21') else 87),(k,len(criteria))
        assert j['url'] in source('history'+k[-2:])[0].decode()
    elif k.startswith('ag'):
        kind='minutes'
        pub='2023-'+k[2:4]+'-'+k[-2:]
        avail=max(pub,sortday(j))
        d=BeautifulSoup(b.decode(),'html.parser')
        title=' '.join(fmt(x) for x in d.select('h1'))+' '+pub
        assert 'DRAFT' in title or '(MEETING TITLE)' in title
        pages=[(a.get('id'),clean(fmt(a))) for a in d.select('.meeting h2,.meeting h3,.meeting h4,.meeting p,.meeting li') if not a.find_parent(['p','li'])]
    elif k=='example':
        kind='example'
        pub='2021-11-29'
        avail=max(pub,sortday(j))
        d=BeautifulSoup(b.decode(),'html.parser')
        title=fmt(d.title)
        pages=[(a.get('id'),fmt(a)) for a in d.select('main > *')]
    elif k in ('button_js','button_css','core_css'):
        kind='source'
        title=j['url'].split('/')[-1]
        pub='2021-11-29'
        avail=max(pub,sortday(j))
        pages=[(None,b.decode())]
    else:
        kind='mail'
        assert j['url'].startswith(fetch.mail)
        receipt=re.search(rb'isoreceived="(\d{14})"',b)[1].decode()
        visible=dt.datetime.strptime(receipt,'%Y%m%d%H%M%S').isoformat()+'Z'
        pub=avail=visible[:10]
        charset=re.search(rb'(?i)<meta charset="([^"]+)"',b)[1].decode()
        d=BeautifulSoup(b.decode(charset),'html.parser')
        title=fmt(d.h1)
        assert len(d.select('pre.body'))==1
        text=clean(d.select_one('pre.body').get_text().strip())
        pages=[('start',t.strip()) for t in text.splitlines() if t.strip()]
    rows=[dict(anchor=anchor,text=s) for anchor,s in pages if s.strip()]
    assert rows and avail<=W[-1],k
    out=dict(id=k,kind=kind,title=title,url=j['url'],dated=pub,available=avail)
    if visible:out['received_utc']=visible
    out['passages']=rows
    return out
def check_git():
    ref=json.loads((P/'pre_may.json').read_text())
    assert ref['commit_date']<'2023-05-17'
    d=BeautifulSoup(source('may22')[0].decode(),'html.parser')
    idx=ref['data'][0]['lines']
    results={}
    for f in ref['data'][1:]:
        b=f['content'].encode()
        assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==f['sha']
        orig=BeautifulSoup(f['content'],'html.parser')
        key=Path(f['path']).stem
        s=d.find(id=key)
        lv=fmt(orig.select_one('.conformance-level'))
        name=fmt(orig.h4)
        n=fmt(s.h4).split()[2]
        assert name in fmt(s.h4) and fmt(s.select_one('.conformance-level'))=='(Level '+lv+')'
        if key!='focus-visible':assert any(n in l and '#'+key+'"' in l and '('+lv+')' in l for _,l in idx)
        paragraphs=[fmt(t) for t in orig.select('p:not(.change):not(.conformance-level),li')]
        assert all(v in fmt(s) for v in paragraphs),(key,[v for v in paragraphs if v not in fmt(s)])
        results[key]=dict(section=n,level=lv,paragraphs=len(paragraphs))
    return results
def run():
    if BUILD:A.mkdir(exist_ok=True)
    refs={**fetch.refs,**fetch.extra(),**fetch.more}
    refs.pop('barrierbreak')
    assert {p.stem for p in D.glob('*.json')}==set(refs)
    for k,v in refs.items():assert source(k)[1]['url']==v
    ids=[k for k in refs if k in fetch.schedule or k.startswith('ag') or k in ('example','button_js','button_css','core_css','msg0309') or re.fullmatch(r'20\d\d\w{6}_\d{4}',k)]
    docs=sorted((record(k) for k in ids),key=lambda r:(r['available'],r['id']))
    assert len(docs)==len(set(r['url'] for r in docs))
    digests={d['id']:store(A/(d['id']+'.json'),d) for d in docs}
    assert set(p.stem for p in A.glob('*.json'))==set(ids)
    byid={d['id']:d for d in docs}
    assert byid['msg0309']['received_utc']=='2023-03-21T16:54:26Z'
    assert any('Move the SC to AAA' in x['text'] and x['anchor']=='r01' for x in byid['ag0321']['passages'])
    assert all(x in str(byid['example']['passages']) for x in ('Space','Enter','Mute','Print Page','aria-pressed'))
    assert byid['may22']['available']=='2023-05-19' and byid['may22']['dated']=='2023-05-17'
    assert all(not re.search(r'\b20(?:2[4-9]|3[0-9])\b',str(r)) for r in docs)
    assert all(r['id']=='may22' for r in docs if F[2]<r['available']<=W[2])
    assert {r['id'] for r in docs if r['kind']=='standard' and r['available']<=W[1]}=={'rec21','cr22','jan22'}
    assert {r['id'] for r in docs if r['kind']=='standard' and r['available']>W[3]}=={'rec22','sep21'}
    demo=BeautifulSoup(source('knowbility')[0].decode(),'html.parser')
    assert '2023-02-22' in demo.time['datetime'] and '2.4.11, Focus Appearance' in fmt(demo)
    assert len(docs)==86 and len([r for r in docs if r['kind']=='mail'])==64
    stages=[]
    previous=set()
    for index,(cut,pub) in enumerate(zip(W,F),1):
        subset=[d for d in docs if d['available']<=cut]
        keys=[d['id'] for d in subset]
        new=[k for k in keys if k not in previous]
        assert set(keys)>=previous and all(byid[k]['available']>cut for k in set(ids)-set(keys))
        assert len(new)>0
        previous=set(keys)
        def body(d):return '\n'.join(p['text'] for p in d['passages'])
        strings=[s for d in subset for s in map(lambda x:x['text'],d['passages'])]
        uniq=list(dict.fromkeys(strings))
        assert not re.search(r'Next message|Next in thread|Next month|Next by date|Latest editor|<script|zoom\.us|[?&]pwd=',str(subset),re.I)
        q=re.compile(r'\b(?:focus(?:ed|es|able|ing)?|keyboards?)\b',re.I)
        matches=[s for s in strings if q.search(s)]
        small=[x['text'] for d in subset if d['kind']=='standard' for x in d['passages'] if x['text'].startswith('Success Criterion ') and q.search(x['text'])]
        latest=[d for d in subset if d['kind']=='standard' and 'WCAG22-' in d['url']][-1]
        latest_focus=[x['text'] for x in latest['passages'] if x['text'].startswith('Success Criterion ') and q.search(x['text'])]
        stages.append(dict(step=index,cut=cut,published=pub,new_n=len(new),new_tokens=sum(TOK(body(byid[k])) for k in new),n=len(keys),kinds=dict(Counter(d['kind'] for d in subset)),tokens=sum(TOK(body(d)) for d in subset),dedup_tokens=TOK('\n'.join(uniq)),matched_passages_tokens=TOK('\n'.join(matches)),sc_hits_tokens=TOK('\n'.join(small)),latest_sc_tokens=TOK('\n'.join(latest_focus)),latest=latest['id'],latest_body_tokens=TOK(body(latest)),new=new,allow={k:digests[k] for k in keys}))
    summary=dict(counters='o200k_base, body only',raw_count=len(refs),readable_count=len(docs),pre_may=check_git(),stages=stages)
    store(P/'stages.json',summary)
    print('Verified, raw',len(refs),'readable',len(docs),'pre-May',summary['pre_may'])
    for row in stages:print({k:v for k,v in row.items() if k not in ('allow','new')})
if __name__=='__main__':run()
