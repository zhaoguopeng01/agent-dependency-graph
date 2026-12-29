"""Historical slot snapshots. Read only public dated schedule exports."""
from fetch import *
from dateutil.parser import parse
ALIAS={'alsa-meeting-2025':'alsa2025'}
def rows(slug):
    slug=ALIAS.get(slug,slug)
    p=RAW/'pretalx'/slug/'changes.html'
    html=BeautifulSoup(get('https://pretalx.com/'+slug+'/schedule/changelog/',p).decode(),'html.parser')
    result=[]
    for it in reversed(html.select('details.changelog-entry')):
        label=it.select_one('summary .text-muted').get_text(' ',strip=True)
        iso=parse(label).date().isoformat()
        a=next(a for a in it.select('a[href]') if '/schedule/v/' in a['href'])
        url=urllib.parse.urljoin('https://pretalx.com/',a['href'])
        version=urllib.parse.unquote(url.rstrip('/').split('/')[-1])
        assert version==it['id']
        result.append(dict(version=version,date=iso,url=url+'export/schedule.json'))
    assert all(a['date']<=b['date'] for a,b in zip(result,result[1:]))
    return result
def path(slug,i):
    return RAW/'pretalx'/ALIAS.get(slug,slug)/('v%03d.json'%i)
def event(slug,i,r):
    data=json.loads(get(r['url'],path(slug,i)))
    s=data['schedule']
    assert s['version']==r['version'],(s['version'],r['version'])
    return s['conference']
def collect(x,all_versions=False):
    slug=x['slug']
    try:
        src=rows(slug)
        if len(src)<4:
            print(slug,'fewer than four versions',len(src),flush=True);return
        conf=event(slug,len(src)-1,src[-1])
        end=conf['start'][:10]
        eligible=[(i,z) for i,z in enumerate(src) if z['date']<end]
        print(slug,len(src),end,'prior',len(eligible),flush=True)
        if all_versions and len(eligible)>=4:
            for i,r in eligible:
                c=event(slug,i,r)
                if c['start'][:10]!=end:print('date discrepancy',slug,i,c['start'],flush=True)
            print('fetched',slug,len(eligible),flush=True)
    except Exception as e:print('ERROR',slug,str(e)[:160],type(e).__name__,flush=True)
if __name__=='__main__':
    assert ALIAS=={'alsa-meeting-2025':'alsa2025'}
    items=[x for x in order() if x['domain']=='T'][int(sys.argv[1]):int(sys.argv[2])]
    with ThreadPoolExecutor(3) as pool:list(pool.map(lambda x:collect(x,sys.argv[-1]=='all'),items))
