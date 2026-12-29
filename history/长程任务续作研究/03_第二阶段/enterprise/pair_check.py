"""Investigate released conflicting_info pairs locally, prior to any predictions."""
from pathlib import Path
from db import D
import json,re,sys,hashlib
def refs():
 rows=json.loads((D/'assets/references.json').read_text());out={}
 for k,r in rows.items():
    if r['ref']['question_type']!='conflicting_info':continue
    dedup={}
    for d in r['details']:
        h=hashlib.sha256((d['doc']+':'+hashlib.sha256(d['text'].encode()).hexdigest()).encode()).hexdigest()
        dedup[h]=dict(d,hash=h)
    assert len(dedup)==2
    out[int(k[-3:])]=dict(q=r['ref'],docs=sorted(dedup.values(),key=lambda d:(d['doc'],len(d['text']),d['title'])))
 return out
RX=[r'(?:20|30)\s*%',r'89\s*%|96\s*%',r'(?:cost.ops|manager|72.hours)',r'kernel launch|stalls?|out of memory|\bOOM\b',r'num_beams|top.k',r'\d+ (?:qps|concurrent)|\b260\b|140\s',r'cosign|sigstore|\bgpg\b|pgp |signing .*manifest',r'\b85\b|≥80|tier 1',r'/v1/(?:capacity|migration)',r'\$0\.\d+|GiB',r'120.?s|180.?s|120\b|180\b',r'super.admin|older than|override',r'[0-9]+ months?|last year',r'\b128\b|1024',r'\bintegrity\b|signature.blob',r'0\.3 ?%|0\.5 ?%|safety sentinel',r'po_fingerprint|UTC|monday|friday',r'250[ ,]?k|250,000|100k|2M\b|10M\b',r'enable_tool_signal|tool.signal',r'\bBYOK\b|customer.managed|CMK']
def candidates(d,k):
 texts=re.split(r'\n|\\n',d['text'])
 return [(i+1,l)for i,l in enumerate(texts) if re.search(RX[k-411],l,re.I)]
if __name__=='__main__':
 rows=refs()
 for k in range(int(sys.argv[1]),int(sys.argv[2])+1):
    r=rows[k]
    for x,d in enumerate(r['docs']):
        z=candidates(d,k);choice=[0,-1]if len(z)>1 else [0]if z else []
        parts=[]
        for i in choice:
            n,l=z[i];m=re.search(RX[k-411],l,re.I);parts.append(str(n)+' '+l[max(0,m.start()-34):m.end()+53])
        print(str(k)+str('ab'[x]),len(z),' | '.join(parts))

