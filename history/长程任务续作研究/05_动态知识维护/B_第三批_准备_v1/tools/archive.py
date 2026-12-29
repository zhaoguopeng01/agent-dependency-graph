"""Optional public GH Archive cross-check. Reads compressed public streams, retains this project only."""
import subprocess, json,sys,gzip,hashlib,io,time,re,concurrent.futures,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P='KellerJordan/modded-nanogpt'
STORE=ROOT/'sources/archive'
def write(f,v):
    buf=(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=1)+'\n').encode()
    if f.is_file():
        if f.read_bytes()!=buf:raise ValueError(f)
    else:
        with f.open("xb") as stream:stream.write(buf)
class Reader:
    def __init__(self,s):
        self.s=s
        self.total=0
        self.sha=hashlib.sha256()
    def read(self,n=-1):
        data=self.s.read(n)
        self.total+=len(data)
        self.sha.update(data)
        return data
def capture(hour):
    if re.fullmatch(r'2025-0[12]-[0-3][0-9]-[0-9]{1,2}',hour) is None:raise ValueError(hour)
    out=STORE/(hour+'.json')
    review=hour in ('2025-01-26-12','2025-01-28-7')
    supplement=STORE/(hour+'.pr.json')
    if out.is_file() and (not review or supplement.exists()):return
    url=f'https://data.gharchive.org/{hour}.json.gz'
    rows=[];snap=[]
    t=time.monotonic()
    with subprocess.Popen(['curl','-fSs','--max-time','220',url],stdout=subprocess.PIPE) as p:
        stream=Reader(p.stdout)
        with gzip.GzipFile(fileobj=stream) as src:
            for l in src:
                if P.encode() not in l:continue
                v=json.loads(l)
                if v['repo']['name']!=P or v['type'] not in {'PushEvent','PullRequestEvent','IssueCommentEvent','PullRequestReviewEvent','PullRequestReviewCommentEvent','IssuesEvent','CreateEvent','CommitCommentEvent'}:continue
                a=v['payload'];r=a.get('pull_request')or a.get('issue')or {}
                c=a.get('comment')or a.get('review')or {}
                if review and r.get('number')==77 and 'pull_request' in a:
                    snap.append(dict(id=v['id'],at=v['created_at'],title=r['title'],head=r['head']['sha'],
                                     body=r.get('body')or '',updated=r['updated_at'],number=77))
                actor=v['actor'].get('login','')
                item=dict(id=v['id'],repo=P,type=v['type'],at=v['created_at'],actor=actor,action=a.get('action',''))
                if v['type']=='PushEvent':
                    item.update(ref=a.get('ref'),head=a.get('head'),before=a.get('before'),size=a.get('size'))
                if v['type']=='CreateEvent':item.update(ref=a.get('ref'),ref_type=a.get('ref_type'))
                if r:item.update(number=r['number'],title=r['title'],url=r['html_url'])
                if r and not c:
                    item.update(body=r.get('body')or '',base=(r.get('base')or {}).get('sha'),head=(r.get('head')or {}).get('sha'),
                                edited=r.get('updated_at'),merged=r.get('merged'),merge=r.get('merge_commit_sha') if r.get('merged')else None)
                if c:item.update(comment_id=c['id'],body=c.get('body')or '',url=c['html_url'],edited=c.get('updated_at'))
                rows.append(item)
        if p.wait()!=0:raise ValueError(hour)
    if stream.total<1000:raise ValueError('incomplete')
    write(out,dict(archive=url,bytes=stream.total,sha256=stream.sha.hexdigest(),rows=rows))
    if review:write(supplement,dict(archive=url,sha256=stream.sha.hexdigest(),proposals=snap))
    print(hour,len(rows),stream.total,round(time.monotonic()-t,1),flush=True)
if __name__=='__main__':
    if not sys.argv[1:]:raise SystemExit('Specify public archive hours as YYYY-MM-DD-H in UTC.')
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as tp:
        jobs={s:tp.submit(capture,s) for s in dict.fromkeys(sys.argv[1:])}
        for k,v in jobs.items():
            try:v.result()
            except Exception as e:print(k,str(e),flush=True)
    if any(j.exception()for j in jobs.values()):raise SystemExit(1)
