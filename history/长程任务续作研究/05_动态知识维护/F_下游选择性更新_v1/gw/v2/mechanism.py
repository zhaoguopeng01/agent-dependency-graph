"""Event-stream dependency maintenance on public Swift/BAT reports. No gold imports."""
from pathlib import Path
import hashlib, json, re
from time import process_time_ns as cpu
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent.parent.parent/'E_有效性维护_v1'/'data'/'asof.json'
GATES={'dev':'2024-05-01','all':'2024-08-01'}
EVENT=re.compile(r'\bS(\d{6}[a-z]+)\b',re.I)
HOME=re.compile(r'the ligo scientific collaboration.{0,120}kagra collaboration reports?|^we identified the .{0,75}candidate s\d+',re.I)
FITS=r'(?P<name>[\w.+-]+\.fits(?:\.gz)?)(?:,\s*(?P<version>\d+))?'
FILE=re.compile(FITS,re.I)
LVK_PATTERNS=[re.compile(p+FITS+q,re.I) for p,q in (
    (r'preferred sky map[^.!?]{0,70}?\bis\s+(?:\S+/)?',''),
    (r'new sky map[,:]?\s+(?:\S+/)?',''),
    (r'for (?:the )?(?:\S+/)?',r'\s+sky map\b'))]
OBSERVED=re.compile(r'(?:observ(?:ing|ed|es)|cover(?:ing|ed|s)?|coverage(?:\s+of)?)\s*'
                    r'(?:(?:about|approximately|roughly)\s+)?(?P<pct>[<>~≈≤≥]?\s*\d+(?:\.\d+)?\s*%)',re.I)

def encoded(o):
    return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def sealed(path,data):
    path=ROOT/path
    if path.exists():
        assert path.read_bytes()==data, path
    else:
        with path.open('xb') as f: f.write(data)


def recover_version(doc,hit,event):
    # A visible Markdown label can omit the comma-version present in its URL.
    # Match only the same label and parenthesized URL, never a distant citation.
    if hit is None or hit.start()<1 or doc[hit.start()-1]!='[':return hit
    link=re.match(r'\]\(https?://[^\s()]+/([\w.+-]+\.fits(?:\.gz)?(?:,\d+)?)\)',doc[hit.end():],re.I)
    if not link:return hit
    ids={'S'+s.lower() for s in EVENT.findall(link.group())}
    if ids and ids!={event}:raise ValueError('Link event mismatch')
    dest=FILE.fullmatch(link[1])
    if not dest or dest['name'].casefold()!=hit['name'].casefold():
        raise ValueError('Link name mismatch')
    if hit['version'] and dest['version'] and dest['version']!=hit['version']:
        raise ValueError('Inconsistent versions in label and URL')
    return dest if dest['version'] else hit

def get_events(rows):
    for x in rows:
        evs=sorted(set('S'+s.lower() for s in EVENT.findall(x['title'])))
        if not evs: continue
        doc=' '.join(x['body'].split())
        report=bool(re.search('guano',x['title'],re.I) and re.search('swift|bat',x['title']+' '+doc,re.I))
        if not report and not HOME.search(doc[:420]): continue
        for event in evs:
            rec=dict(event=event,id=x['id'],utc=x['utc'],map=None,version=None)
            if report:
                q=OBSERVED.search(doc)
                # The observed percentage in the GW localization is distinct from
                # posterior probability within the BAT coded field of view.
                pct=q['pct'].strip() if q else None
                maps=list(FILE.finditer(doc))
                hit=min(maps,key=lambda f:abs(f.start()-(q.end() if q else 0)),default=None)
                hit=recover_version(doc,hit,event)
                rec.update(coverage=pct,number_of_mentions=len(maps),
                           coverage_text=q[0] if q else None)
                role='bat'
            else:
                retracted=re.search(r'retraction|retracted|no longer considered',x['title']+' '+doc[:500],re.I)
                hit=None if retracted else next((m for pat in LVK_PATTERNS if (m:=pat.search(doc))),None)
                role='withdraw' if retracted else 'map' if hit else 'other'
            if hit:
                rec.update(map=hit['name'],version=hit['version'])
            yield dict(role=role,**rec)

def name(row):
    return (row.get('map') or '').casefold()
def version(row):
    return name(row),row.get('version')

class Registry:
    """Map facts are kept on the event. Derived rows refer to it by join.
    Never copy a stale current-map reference into a historical row."""
    def __init__(self,arm):
        self.arm=arm
        self.maps={};self.hist={};self.state={};self.index={}
        self.examined=0
    def key(self,row):
        return (row['event'], name(row) if self.arm=='reverse' else '*')
    def update(self,row):
        k,e=row['id'],row['event']; prev=self.maps.get(e,{})
        if row['role']=='bat':
            assert k not in self.hist
            self.hist[k]=row
            self.index.setdefault(self.key(row),[]).append(k)
            todo=[k]
        elif row['role'] in ('map','withdraw'):
            self.maps[e]=row
            todo=[]
            if version(prev)!=version(row):
                todo.extend(self.index.get(self.key(row),()))
                if prev and self.key(prev)!=self.key(row):
                    todo.extend(self.index.get(self.key(prev),()))
        else:
            todo=[]
        for doc in todo:
            old=self.hist[doc]; now=self.maps.get(e,{})
            match=bool(name(old) and name(now)==name(old))
            warn=bool(match and old['version']!=None and now['version']!=None and old['version']!=now['version'])
            self.state[doc]=(match,warn)
        self.examined+=len(todo)
        return sorted(todo)
    def payload(self):
        queue={'current':{},'review':{}}
        for k,(match,warn) in self.state.items():
            r=self.hist[k];mp=self.maps.get(r['event'],{})
            queue['current' if match else 'review'][k]=dict(
                event=r['event'],official=mp.get('id'),version_alert=warn)
        return dict(history=self.hist,official=self.maps,**queue)
    def index_bytes(self):
        return len(encoded([[*key,li] for key,li in self.index.items()]))

def replay(events,arm,trace=False):
    reg=Registry(arm);log=[]
    for row in events:
        examined=reg.update(row)
        if trace:
            log.append(dict(trigger=row['id'],event=row['event'],utc=row['utc'],
                            role=row['role'],checked=examined,asof=reg.payload()['current'] | {}))
            # Store both queues after every admissible trigger for direct inspection.
            q=reg.payload()
            log[-1].update(review=q['review'])
    return reg,log

def parse(raw,gate):
    seq=[x for x in json.loads(raw) if '2024-01-01'<=x['utc']<GATES[gate]]
    seq.sort(key=lambda x:(x['utc'],int(x['id'])))
    return len(seq),list(get_events(seq))

def fixed(gate):
    raw=SOURCE.read_bytes()
    n,events=parse(raw,gate)
    merged=dict(source_sha256=hashlib.sha256(raw).hexdigest(),n=n,events=events)
    for arm in ('event','reverse'):
        reg,log=replay(events,arm,True)
        merged[arm]=dict(log=log,checked=reg.examined,index_bytes=reg.index_bytes(),
                         delivery=reg.payload())
        print(gate,arm,'events',len(events),'history',len(reg.hist),'checked',reg.examined)
    sealed(gate+'.json',(json.dumps(merged,sort_keys=True,indent=1,ensure_ascii=False)+'\n').encode())
    a,b=[merged[arm] for arm in ('event','reverse')]
    assert a['delivery']==b['delivery']
    assert [{k:v for k,v in r.items() if k!='checked'} for r in a['log']]==[
        {k:v for k,v in r.items() if k!='checked'} for r in b['log']]
    if gate=='all':
        d=json.loads((ROOT/'dev.json').read_bytes())
        assert events[:len(d['events'])]==d['events']
        for arm in ('event','reverse'):
            assert merged[arm]['log'][:len(d['events'])]==d[arm]['log']

def bench(gate,n=51):
    # Audit serialization and scoring are not part of the operational service.
    # Read, parse, extract, maintain, materialize & encode the three output tables.
    times={'event':[],'reverse':[]}
    for i in range(n+1):
        for arm in (('event','reverse') if i%2 else ('reverse','event')):
            t=cpu();raw=SOURCE.read_bytes();u=cpu()
            count,events=parse(raw,gate);v=cpu()
            r,_=replay(events,arm);w=cpu()
            length=len(encoded(r.payload()));z=cpu()
            if i: times[arm].append([u-t,v-u,w-v,z-w,z-t])
    labels=['read','parse_extract','maintain','render','total']
    out=dict(unit='ns',raw=times,fields=labels,source_bytes=len(raw),delivery_bytes=length)
    out['medians']={a:dict(zip(labels,map(median,zip(*ts)))) for a,ts in times.items()}
    out['paired_reverse_minus_event_ns']=median(b[-1]-a[-1] for a,b in zip(times['event'],times['reverse']))
    sealed(gate+'_cpu.json',encoded(out)+b'\n')
    print(out['medians'],out['paired_reverse_minus_event_ns'])

if __name__=='__main__':
    gate=sys.argv[1]
    assert gate in GATES
    if len(sys.argv)>2 and sys.argv[2]=='bench':bench(gate)
    else:fixed(gate)
