"""Read-only replay from public dev lists. No label is used in this layer."""
from acquire import *
import re, email, email.policy, email.utils, mailbox, collections, unicodedata
from bs4 import BeautifulSoup
from functools import lru_cache
from datetime import datetime as DT
from io import BytesIO
from collections import Counter,defaultdict
SHORT=dict(airflow='F', arrow='A', maven='M', spark='S', iceberg='I')
OUT=ROOT/'results'
C0='2025-01-01'; C1='2025-04-01'; C2='2025-05-01'
VOTE=re.compile(r'\b(?:vote|voting|ballot)s?\b',re.I)
RESULT=re.compile(r'\b(result\w*|cancel\w*|passed|failed|clos(?:ed|ing)|reject\w*|abort\w*)\b',re.I)
RE=re.compile(r'^(?:R[Ee]|AW|F[Ww][Dd]?|SV|回复|答复|答覆|转发|TR|RES|RÉP|Réf|Antw|Antwort|WG)\s*[\:：]\s*',re.I)
ADDR=re.compile(r"(?<![\w.+-])[A-Za-z0-9_.%+-]+@(?:[A-Za-z0-9-]+\.)+[a-zA-Z]{2,}")
def clean(s):
    return str(s or '').replace('\x00','').replace('\r\n','\n').replace('\r','\n').strip()
def flat(s):return ' '.join(clean(s).split())
def anon(s):return 'u'+h(s.lower().strip().encode())[:10]
def mask(s):return ADDR.sub(lambda m:'['+anon(m.group())+']',s)
def title(x):
    s=flat(unicodedata.normalize('NFKC',x)).casefold()
    while True:
        q=RE.sub('',s)
        if q==s:return q
        s=q
def clean_content(msg):
    part=msg.get_body(preferencelist=('plain','html'))
    if part is None:return '','missing'
    try:s=part.get_content()
    except (LookupError,UnicodeDecodeError):
        s=(part.get_payload(decode=True)or b'').decode('utf8','replace')
    if part.get_content_type()=='text/html':s=BeautifulSoup(str(s),'lxml').get_text(separator='\n')
    return clean(s),part.get_content_type()
def first(s):
    return clean(re.split(r'(?mi)^[ \t]*(?:>|(?:on |Le |Am |Op |Em |在|于|El ).{1,260}(?:wrote|a écrit|schreef|schrieb|escreveu|写道|escribió)[\s:：]*$|-{3,}\s*(?:Original Message|Forwarded message)|From:\s+\S+|_{8,})',s)[0])
def digest_id(s):return h(s.strip().encode())[:24]
def links(s):return [digest_id(k) for k in re.findall('<([^<>]+)>',s or '')]
def parse(p,path):
    f=mailbox.mbox(str(path),factory=lambda b:email.message_from_binary_file(b,policy=email.policy.default),create=False)
    try:
        for i,m in enumerate(f):
            hdr=f.get_bytes(i,from_=True).split(b'\n',1)[0].decode('ascii','replace')
            match=re.match(r'^From dev-return-(\d+)-.*?@'+p+r'\.apache\.org\s+(.+)$',hdr)
            if not match:raise ValueError((i,hdr[:90]))
            seq=int(match[1]);ts=DT.strptime(match[2].strip(),'%a %b %d %H:%M:%S %Y').isoformat()
            subject=flat(m.get('Subject'))
            name,author=email.utils.parseaddr(str(m.get('From')or''),strict=False)
            content,mode=clean_content(m)
            mid=links(str(m.get('message-id')or''))
            parents=list(dict.fromkeys(links(str(m.get('references')or''))+links(str(m.get('in-reply-to')or''))))
            text=mask(content);s=mask(subject)
            yield dict(id=SHORT[p]+str(seq),ts=ts,file=path.name,line=i+1,project=p,n=seq,mid=mid[0] if mid else 'missing'+str(seq),
                    refs=parents,author=anon(author or name),name=mask(flat(name)),subject=s,
                    body=text,kind=mode,body_sha=h(content.encode()),top=first(text),problems=[type(q).__name__ for q in m.defects])
    finally:f.close()
def build(p,preview=False):
    months=[SRC/f'{p}_{d}.mbox' for d in MONTHS] if p!='iceberg' else [SRC/'format_iceberg_202508.mbox']
    data=[r for path in months if path.exists() or not preview for r in parse(p,path)]
    data.sort(key=lambda r:(r['ts'],r['n']))
    assert data and len(set(x['id'] for x in data))==len(data)
    byid={};titles=defaultdict(list)
    for j,r in enumerate(data):
        prev=[byid[ref] for ref in r['refs']if ref in byid]
        r['parent']=prev[-1]['id'] if prev else ''
        r['thread']=prev[-1]['thread']if prev else r['id']
        r['j']=j
        r['root_subj']=title(r['subject'])
        byid[r['mid']]=r
    seqs={x['n'] for x in data};gaps=sorted(set(range(min(seqs),max(seqs)+1))-seqs)
    audit=dict(project=p,messages=len(data),first=data[0]['ts'],last=data[-1]['ts'],quarter=sum(C0<=x['ts']<C1 for x in data),
         modes=dict(Counter(x['kind']for x in data)),missing_body=[x['id']for x in data if not x['body']],
         defects=[x['id'] for x in data if x['problems']],missing_mid=[x['id'] for x in data if x['mid'].startswith('missing')],
         gaps=gaps,duplicate_mid=[x['id']for x in data if byid[x['mid']]!=x],missed_parent=sum(bool(x['refs'])and not x['parent'] for x in data),
         monthly=dict(Counter(x['file']for x in data)),cross_archive=[x['id']for x in data if x['ts'][:7] not in x['file']])
    print(p,{k:len(v)if isinstance(v,list)else v for k,v in audit.items()},flush=True)
    if not preview:
        record(OUT/f'{p}.check.json',audit)
        freeze(OUT/f'{p}.jsonl',''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in data).encode())
    return data
@lru_cache(None)
def load(p):
    return [json.loads(l)for l in (OUT/f'{p}.jsonl').read_text().splitlines()]
def events(p,quarter=True):
    return [x for x in load(p) if not quarter or C0<=x['ts']<C1]
def db(projects=P):return {r['id']:r for p in projects for r in load(p)}
def report(data,lim=110):
    titles={}
    for r in data:
        if C0<=r['ts']<C1 and VOTE.search(r['subject']):
            titles.setdefault(r['root_subj'],[]).append(r)
    for k,rr in titles.items():
        print(rr[0]['id'],rr[0]['ts'][:10],len(rr),rr[0]['parent']or '-',rr[0]['subject'][:lim])
if __name__=='__main__':
    if sys.argv[1]=='build':
        for p in sys.argv[2:]or P:build(p)
    elif sys.argv[1]=='preview':report(build(sys.argv[2],True))
    elif sys.argv[1]=='report':
        for p in sys.argv[2:]or P:report(load(p))
