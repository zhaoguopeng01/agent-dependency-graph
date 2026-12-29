"""Optional, public Hugging Face commit index. Archive only revision names, dates and file sizes."""
import sys, json, subprocess, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from history import DATES
P=Path(__file__).resolve().parent
route='https://huggingface.co/api/models/bigscience/tr11-176B-logs'
def query(url):
    data=subprocess.check_output(['curl','-sSL','--max-time','20','--retry','1',url])
    try:return json.loads(data)
    except Exception:raise ValueError('public API not available') from None
def page(k):
    base=route+'/commits/main?p='+str(k)+'&limit=1000'
    data=query(base)
    if type(data)!=list:raise ValueError(str(data)[:180])
    print(k,len(data),[x['date'] for x in data[::max(1,len(data)-1)]],flush=True)
    return [dict(hash=x['id'],utc=x['date']) for x in data]
def file(r):
    u=route+'/tree/'+r['hash']+'/logs/main'
    rows=query(u)
    if type(rows)!=list:raise ValueError(str(rows)[:180])
    one,=[x for x in rows if x['path']=='logs/main/main_log.txt']
    return dict(r,bytes=one['size'],id=one['oid'],sha256=one.get('lfs',{}).get('oid'))
def main():
    page0=page(0)
    if len(page0)<900:return
    allr=page0
    for k in range(1,10):
        if allr[-1]['utc'][:10]<DATES[0]:break
        allr+=page(k)
    assert allr[-1]['utc'][:10]<DATES[0]
    assert len(set(v['hash'] for v in allr))==len(allr)
    assert all(v['utc']>=w['utc'] for v,w in zip(allr,allr[1:]))
    dates=[]
    for d in DATES:
        ix=next(i for i,v in enumerate(allr) if v['utc'][:10]<=d)
        dates.append(dict(through=d,visible=allr[ix],next_item=allr[ix-1]))
    with ThreadPoolExecutor(max_workers=3) as pool:
        for a,f in zip(dates,pool.map(file,(a['visible'] for a in dates))):
            a['visible']=f;print(a,flush=True)
    with (P/'hf_index.json').open('x') as out:out.write(json.dumps(dict(api=route,commits_checked=len(allr),stages=dates),indent=2)+'\n')
if __name__=='__main__' and sys.argv[1:]==['--fetch']:main()
