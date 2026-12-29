"""Audit only. Static section locators and rough costs of a simple current-source path.
Run from this directory with python3 -B wcag_scan.py. Never import these into search.
"""
from pathlib import Path
import hashlib,json,re,sys,os
from bs4 import BeautifulSoup
P=Path(__file__).resolve().parent
D=P.parent/'env_wcag'/'raw'
sys.path.insert(0,'/private/tmp/p2_django_meter313_1219')
os.environ['TIKTOKEN_CACHE_DIR']=str(P.parents[2]/'C_P2_Django_v1/meter_cache')
import tiktoken
enc=tiktoken.get_encoding('o200k_base')
def norm(tag):return ' '.join(tag.get_text(' ',strip=True).split())
def count(tag):return len(enc.encode_ordinary(norm(tag)))
def get(k):
    blob=(D/(k+'.body')).read_bytes()
    meta=json.loads((D/(k+'.json')).read_text())
    assert hashlib.sha256(blob).hexdigest()==meta['sha256']
    return BeautifulSoup(blob.decode('windows-1252' if k=='msg0309' else 'utf-8'),'html.parser'),meta
def scan(k):
    soup,m=get(k)
    cols={}
    extra={'non-text-contrast','name-role-value','label-in-name','on-input','parsing','bypass-blocks'}
    scanned=0
    for h in soup.select('h4'):
        num=re.search(r'Success Criterion (\d+\.\d+\.\d+)',norm(h))
        if not num:continue
        scanned+=1
        area=h.find_parent('section')
        sid=area['id']
        t=norm(area)
        match=bool(re.search('keyboard|focus',t,re.I))
        if not(match or sid in extra):continue
        level=re.search(r'\(Level (A{1,3})\)',t)
        assert sid not in cols
        cols[sid]=dict(num=num[1],level=level[1] if level else 'removed',direct=match,
                      tokens=count(area),hash=hashlib.sha256(t.encode()).hexdigest())
    assert extra<=cols.keys(),k
    pieces=[soup.find(id='sotd'),soup.find(id='x5-2-1-conformance-level').find_parent('section')]
    if soup.find(id='items-at-risk'):pieces.append(soup.find(id='items-at-risk'))
    for term in ('change-of-context','keyboard-interface','user-interface-components','focus-indicator','perimeter'):
        x=soup.find(id='dfn-'+term)
        if x:pieces.append(x.find_parent('dt').find_next_sibling('dd'))
    return dict(url=m['url'],raw_sha256=m['sha256'],last_modified=m['modified'],
                sections_scanned=scanned,direct=sum(x['direct'] for x in cols.values()),
                criteria=cols,context=sum(count(a) for a in pieces),
                total=sum(x['tokens'] for x in cols.values())+sum(count(a) for a in pieces))
def report():
    idx={k:scan(k)for k in 'rec21 sep21 cr22 jan22 may22 pr22 rec22'.split()}
    for k,num,level,fa,minimum,enhanced in (('jan22','2.4.11','AA','A','2.4.12','2.4.13'),
                            *((x,'2.4.13','AAA','AA','2.4.11','2.4.12') for x in ['may22','pr22','rec22'])):
        x=idx[k]['criteria']
        assert (x['focus-appearance']['num'],x['focus-appearance']['level'])==(num,level)
        assert x['focus-visible']['level']==fa
        assert (x['focus-not-obscured-minimum']['num'],x['focus-not-obscured-enhanced']['num'])==(minimum,enhanced)
        assert x['focus-not-obscured-minimum']['level']=='AA'
    for k,v in idx.items():
        assert v['sections_scanned']==(78 if k.endswith('21') else 87)
        assert v['direct']==(10 if k.endswith('21') else 13)
        assert v['criteria']['no-keyboard-trap']['level']=='A'
    example=count(get('example')[0].body)
    msg=get('msg0309')[0].find('pre')
    assert 'move Focus Appearance to AAA' in norm(msg)
    sizes=[]
    for i,(a,b) in enumerate((('rec21','jan22'),('rec21','jan22'),('rec21','may22'),
                              ('rec21','pr22'),('sep21','rec22')),1):
        sizes.append(dict(stage=i,latest=[a,b],total=idx[a]['total']+idx[b]['total']+example+(count(msg) if i==2 else 0)))
    return dict(scenario='upper access counterfactual; no original timestamp inference',button=example,mail=count(msg),
                object_read=sizes,versions=idx)
if __name__=='__main__':
    a=report()
    out=P/'wcag_scan.json'
    if sys.argv[1:]==['--save']:out.write_text(json.dumps(a,ensure_ascii=False,indent=2)+'\n')
    assert a==json.loads(out.read_text())
    print('WCAG',sum(x['sections_scanned'] for x in a['versions'].values()),a['object_read'])
