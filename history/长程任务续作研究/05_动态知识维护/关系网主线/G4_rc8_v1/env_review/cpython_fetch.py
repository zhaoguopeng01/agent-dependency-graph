"""Optional public-source refresh into a new directory. Keep only announcement evidence."""
import sys,json,subprocess,hashlib
from pathlib import Path
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
topics=['python-3-14-release-candidate-1-is-go/99754','early-3-14-0-rc2-and-extra-rc3/102151','python-3-14-0rc2-and-3-13-7-are-go/102403','python-3-14-0rc3-is-go/103815','python-3-14-0-final-is-here/104210']
dates=['2025-07-22','2025-08-12','2025-08-14','2025-09-18','2025-10-07']
class Text(HTMLParser):
    def __init__(self):super().__init__();self.out=[]
    def handle_data(self,t):self.out.append(t)
def fetch(url):
    return subprocess.check_output(['curl','--fail','-sSL','--max-time','25','--retry','1',url])
def one(i):
    base='https://discuss.python.org/t/'+topics[i]
    x=json.loads(fetch(base+'/1.json'))['post_stream']['posts']
    out=[]
    for p in x:
        if p['post_number']!=1 and not (i==1 and 1<p['post_number']<=3):continue
        t=Text();t.feed(p['cooked'])
        out.append(dict(url=base+'/'+str(p['post_number']),created=p['created_at'],updated=p['updated_at'],version=p['version'],
                   body_hash=hashlib.sha256(p['cooked'].encode()).hexdigest(),body=''.join(t.out).strip()))
    assert out[0]['created'][:10]==dates[i]
    return out
if __name__=='__main__':
    dest=Path(sys.argv[1]);dest.mkdir(exist_ok=False)
    with ThreadPoolExecutor(3) as pool:
        jobs=[pool.submit(one,i) for i in range(5)]
        for i,j in enumerate(jobs,1):
            try:
                r=j.result()
                print(i,[(s['created'],s['updated'],s['version']) for s in r])
                (dest/('T%d.json'%i)).write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
            except Exception as ex:print(i,ex)
