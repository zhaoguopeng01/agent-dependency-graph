"""Release packet from the same Network and the archived public mail parser."""
from maintain8 import Archive,UseNet,pack,unpack
from adapt_air import Airflow,intake,blank,apply
from collections import defaultdict
import re
LINK='https://pypi.org/project/apache-airflow-providers-'
ROLES={'DRAFT':'候选，等决定','READY':'可拟公告，未证发布','CHECK':'版本冲突，暂停变更，待核',
       'LIVE':'该轮已公告，当前能否使用另看可用表','CANCEL':'该轮取消','OUT':'该轮排除'}
def policy(k,r):
    value=r['value']
    if k[1]=='board':
        return ROLES[value],('pending' if value=='CHECK' else 'valid')
    if k[1]=='withdrawal':return '撤包，不改历史决定','valid'
    if k[1]=='live':return ('当前公告可用，未证部署','valid') if value else ('移出可用','revoked')
    if k[1]=='todo':return ('保持待办','valid') if value else ('关闭该包待办','valid')
    raise KeyError(k)

class Releases(Airflow):
    def __init__(self):
        super().__init__()
        self.bank=Archive()
        self.net=UseNet('airflow',self.bank,policy)
        self.meta={};self.interrupted=False
    def receive(self,mails):
        def visible():
            for x in mails:
                names=set(re.findall(r'apache-airflow-providers-([a-z0-9-]+)/',x['top'].lower()))
                if self.bank.receive(x['id'],x['ts'],x['subject'],x['top'],names,x['mid']):
                    yield x
        for e in intake(visible()):
            if self.interrupted:raise RuntimeError("restart from source")
            sid=e['id']
            if self.bank.clock!=e['utc'] or sid!=next(reversed(self.bank.docs)):raise ValueError('visibility')
            self.meta[sid]=e
            yield e
    def step(self,e):
        if self.interrupted:raise RuntimeError('restart from source')
        try:return super().step(e)
        except Exception:
            self.interrupted=True
            raise
    @classmethod
    def restore(cls,mails,last):
        # Consume no mail beyond the failed event. Return the live parser, not a fresh parser.
        a=cls();events=a.receive(mails)
        for e in events:
            delta=a.step(e)
            if e['id']==last:return a,e,delta,events
        raise ValueError('unavailable prefix')
    def packet(self,e):
        if self.interrupted:raise RuntimeError('restart from source')
        if not self.net.trace or e['id']!=self.net.trace[-1]['event']:raise ValueError('uncommitted or historical query')
        bank=self.bank;n=self.net;sid=e['id'];r=e['round'];now=e['utc']
        cards={};codes={};need=defaultdict(set);need[sid]
        def code(key,pkg):
            c=n.card(key)
            if not c:return None
            val,st,sc,refs,use,permit=c
            if st=='revoked' and n.record(key)['event']!=sid:return None
            for ref in refs:need[ref].add(pkg)
            group=(tuple(refs),st,use,permit)
            i=codes.setdefault(group,str(len(codes)+1))
            return [val,i]
        for pkg,v in sorted(e['candidates'].items()):
            keys=[(r+'/'+pkg,'board'),(pkg,'live'),(pkg,'todo')]
            cards[pkg]=[v]+[code(k,pkg) for k in keys]
            # A conflicting or insufficient announcement can be absent from the change log.
            if cards[pkg][1][0]=='CHECK':
                for i in bank.find([pkg],now):
                    a=self.meta.get(i)
                    if a and a['round']==r and pkg in a['scope']:need[i].add(pkg)
        # An omitted package must not silently disappear from the global work queue.
        standing={pkg:code((pkg,'todo'),pkg) for pkg in sorted(self.state['todo'])
                  if pkg not in cards}
        sources={};links={};kinds={}
        for i,names in sorted(need.items()):
            d=bank.docs[i];x=self.meta[i]
            keep=[];paths=[]
            for no,line in enumerate(d['body'].splitlines(),1):
                if line.startswith(LINK):
                    name,version=line[len(LINK):].split('/',1)
                    if name in names:paths.append([no,name,version])
                elif line.strip() and (x['type'] not in ('open','announce')
                     or re.search(r'\bprovider\s+\d+\.|exclud|release[d. ]|proposal|vot(e|ing)\b',line,re.I)):
                    keep.append(no)
            if paths:links[i]=paths
            kinds[i]=[x['round'],x['type'],x['warnings']]
            sources[i]=bank.clip(i,now,keep)
        return pack(dict(through=now,source=sid,round=r,
            schema='每包依次为候选、本轮公告板、当前可用、待办。后三列为[值,依据组]或空。组为[来源,记录状态,用途,执行资格]。空不证明已部署。按包独立处理。',
            sourceSchema='原件为时间、题目和去引文正文合计的版本散列、题目、行号与原句。链接行用[行号,包名,版本尾串]表示，按 prefix+包名+"/"+尾串还原。',
            prefix=LINK,objects=cards,other_pending=standing,groups={j:[list(q),s,u,a] for (q,s,u,a),j in codes.items()},
            roles=kinds,sources=sources,links=links))

def deliver(packet,previous):
    """No graph or later mail access. Preserve earlier rounds outside this packet."""
    d=unpack(packet);r=d['round'];patch=blank()
    for pkg,(v,b,l,q) in d['objects'].items():
        for f,k,entry in [('board',r+'/'+pkg,b),('live',pkg,l),('todo',pkg,q)]:
            val=entry[0] if entry else None
            if val!=previous[f].get(k):patch[f][k]=val
    apply(previous,patch)
    return patch
