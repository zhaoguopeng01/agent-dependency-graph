"""Check later branch records. These files are external outcome evidence only."""
from acquire import *
from urllib.parse import urlencode
opts=[('branch-4.0','2025-03-19','2025-03-20','49984'),('master','2025-04-01','2025-04-03','50253'),('master','2025-04-07','2025-04-08','50197')]
def collect(fetch):
    out=[]
    for branch,s,e,n in opts:
        base='https://api.github.com/repos/apache/spark/commits?'
        url=base+urlencode(dict(sha=branch,since=s+'T00:00:00Z',until=e+'T00:00:00Z',per_page=100))
        file=SRC/f'branch_{n}.json'
        if fetch and not file.exists():
            with urlopen(Request(url,headers={'User-Agent':'Historical-actions-research/1.0'}),timeout=40)as res:
                raw=res.read();records=json.loads(raw)
            selected=[dict(url=x['html_url'],summary=x['commit']['message'].splitlines()[0],closed_by=[l for l in x['commit']['message'].splitlines()if 'Closes #'+n in l],when=x['commit']['committer']['date']) for x in records]
            record(file,dict(url=url,when=utc(),archive=h(raw),records=selected))
        data=json.loads(file.read_text());assert data['url']==url
        for r in data['records']:
            if r['closed_by']:out.append(dict(pr=n,branch=branch,**r))
    print(out)
    record(SRC/'later_commits.json',out)
if __name__=='__main__':collect('--fetch'in sys.argv)
