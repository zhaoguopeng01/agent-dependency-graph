"""Evaluation side only. Never imported by the methods."""
from maintain8 import *
from observe8 import Observations,register,PROJECT,DATES
from adapt_e import facts,topics
import json,csv,re,tempfile,time,hashlib
from codec8 import tokens
from checks import check_e
from pathlib import Path
from collections import defaultdict
OUT=ROOT/'results'
def obj(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,data,write):
    path=OUT/name; text=fmt(data)+'\n'
    if not path.exists() and write:
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('x') as f:f.write(text)
    assert path.read_text()==text,name
def meter(name):
    return (time.process_time(),time.perf_counter())
def elapsed(t):
    return [round((a-b)*1000,2) for a,b in zip(meter('end'),t)]
def record_files(log,branch,at,packet,files):
    with tempfile.TemporaryDirectory() as temp:
        dest=Path(temp)
        for k,v in files.items():(dest/k).write_bytes(v)
        assert log.accept(branch,at,packet,dest,files)
    return {k:len(v) for k,v in files.items()}
def controls():
    bank=Archive()
    assert bank.receive('a','01','x','first',['x'])
    assert not bank.receive('a','01','x','first',['x'])
    assert not bank.receive('b','02','x','first',['x'],'a')
    assert bank.receive('c','03','renamed','late',['x','y'])
    assert bank.find(['x','y'],'01')==['a'] and bank.find(['y'],'03')==['c']
    def reject(fn):
        try:fn()
        except (ValueError,KeyError):return
        raise AssertionError('unprotected')
    reject(lambda:bank.clip('c','02',[1]))
    reject(lambda:bank.receive('a','04','x','replaced'))
    reject(lambda:bank.receive('b','04','x','overwrite'))
    assert not bank.receive('b','02','x','first',['x'],'a')
    def decide(k,r):return r['value'] if r['status']=='valid' else 'hold',r['status']
    net=UseNet('one',bank,decide);key=('x','ship')
    def commit(g,i,ref,scope='now'):
        g.begin(str(i),str(i));g.put(key,7,[ref],scope=scope);return g.commit()
    commit(net,'01','a');saved=deepcopy(net.trace)
    reject(lambda:commit(net,'02','c'))
    assert net.trace==saved and not net._open and net.card(key)[3]==['a']
    child=net.branch('two')
    assert child.archive is not net.archive and child.bank is not net.bank
    assert [r['changes'] for r in commit(child,'03','c')]==[['sources'],['sources']]
    assert child.card(key,1)==net.card(key) and child.card(key)[3]==['c']
    assert child.read_for(key,'other') is None and child.links_at(1)==child.links_at(2)
    assert not commit(child,'04','c')
    reject(lambda:commit(child,'05','bad'))
    assert child.trace[-1]['time']=='04'
    reject(lambda:commit(child,'02','a'))
    commit(child,'06','c','past')
    assert child.read_for(key,'now') is None and net.read_for(key,'now')
    def claim(s,**kw):
        return dict(dict(id=s,origin=s,decision=True,scope='deploy',seen=1,rank=2,**{'from':2}),**kw)
    a,b,d=claim('a',until=3),claim('b'),claim('d',seen=3)
    rule=[['a','b'],['d']]
    def solve(t,rows):return assess(t,'deploy',rows,rule)
    assert solve(1,[a,b,d])[1]=='future' and solve(2,[a,b,d])==(True,'valid',['a','b'])
    assert solve(3,[a,b,d])==(True,'valid',['d'])
    assert solve(3,[a,b])[1]=='pending' and solve(3,[a])[1]=='revoked'
    assert solve(2,[a,claim('b',origin='a')])[1]=='pending'
    assert solve(2,[a,claim('b',scope='view')])[1]=='pending'
    assert solve(2,[a,claim('b',rank=None)])[1]=='pending'
    assert solve(2,[a,b,claim('d',decision=False)])[1]=='pending'
    assert solve(2,[a,b,claim('d',decision=False,rank=1)])[0] is True
    assert solve(2,[a,b,claim('d',signal='conflict')])[1]=='pending'
    assert solve(2,[a,claim('d',signal='unknown')])[1]=='pending'
    assert solve(2,[claim('d',seen=3)])[1]=='pending'
    packet=pack({'note':'未核'});log=CommitLog()
    reject(lambda:unpack(dict(packet,frame='{}')))
    expected={'a':b'pass'};record_files(log,'g',1,packet,expected);old=deepcopy(log.files)
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)
        assert not log.accept('g',2,packet,path,expected)
        (path/'a').write_bytes(b'claimed')
        assert not log.accept('g',3,packet,path,expected)
        assert old==log.files
    return dict(named=['monotone commit','alias collision','idempotence','copy','alias search','no future','no overwrite','rollback','branch',
            'sources only','historic lookup','scope','expiry','late alternative','incomplete AND',
            'same origin','authority','conflict','priority','counterevidence','unknown','corrupt packet',
            'missing file','wrong bytes'],receipts=log.history)

def check_evidence(packet,bank):
    raw=unpack(packet)
    assert tokens(packet['frame'])==packet['tokens']
    for sid,(at,h,title,clips) in raw['sources'].items():
        doc=bank.docs[sid]
        assert at==doc['at'] and title==doc['title'] and h==sha(fmt([title,doc['body']]))
        assert at<raw['before'] if 'before' in raw else at<=raw['through']
        for num,line in clips:assert doc['body'].splitlines()[num-1]==line
    return raw
def run_e(write=False):
    t=meter('E')
    docs=obj(check_e.E/'data/asof.json');start=elapsed(t)
    a=Observations();i=0;past=defaultdict(list);seen=[];entries=[];views=[];outputs=[];log=CommitLog()
    stats=Counter();rebuild_ms=[0,0];cost=[0,0]
    for n,end in enumerate(DATES[1:],1):
        while i<len(docs) and docs[i]['utc']<end:
            d=docs[i];i+=1
            t=meter('input');patches=a.ingest(d);cost=[x+y for x,y in zip(cost,elapsed(t))]
            for p,o,patch in patches:
                g=a.net[p]
                past[p,o].append((d['id'],facts(d,p,o)[0]))
                t=meter('full')
                allrows={(event,k):[v,st,scope,refs] for (pr,event),hist in past.items() if pr==p
                    for k,(v,refs,st,scope) in check_e.direct(hist).items()}
                rebuild_ms=[x+y for x,y in zip(rebuild_ms,elapsed(t))]
                assert {k:view(v) for k,v in g.fields.items() if not k[1].startswith(PREFIX)}==allrows
                assert {k for k in g.fields if k[1].startswith(PREFIX)}=={usekey(k) for k in allrows}
                for key,v in allrows.items():
                    card=g.card(key);assert card[:4]==v and card[5]==v[1]
                    if key[1]=='action':
                        assert {'CHECK':'待核','DROP':'停止','LOW':'降低','KEEP':'普通','TRACK':'轨迹','CASCADE':'级联'}[v[0]] in card[4]
                    if v[2]=='historical-only':assert '只作历史' in card[4]
                    if key[1]=='area':assert all(s in card[4] for s in ('90%','平方度','原图'))
                seen.append((p,len(g.trace),o,{k:g.card(k) for k in allrows if k[0]==o}))
                stats['prefixes']+=1
                stats['compared']+=len(allrows)
                stats['sources_only']+=sum(c['changes']==['sources'] and not c['key'][1].startswith(PREFIX) for c in patch)
        this=[]
        for p in PROJECT:
            t=meter('bundle')
            packet=a.handover(p,a.targets[p],end)
            rows,notes=register(packet,n)
            files={'register.json':fmt(rows).encode(),'notes.txt':'\n'.join(notes).encode()}
            sizes=record_files(log,p,end,packet,files)
            cost=[x+y for x,y in zip(cost,elapsed(t))]
            raw=check_evidence(packet,a.bank)
            assert packet['tokens']<=16384
            for row,note in zip(rows,notes,strict=True):
                for k,r in raw['objects'][row['event']].items():
                    assert set(r[3])<=raw['sources'].keys()
                    assert r[1]=='revoked' or r[4]+' '+str(r[0]) in note
                    if k not in ('external',) and r[1]=='valid':
                        assert any(raw['sources'][s][3] for s in r[3])
            this.extend(rows)
            entries.append(dict(shift=n,project=p,rows=len(rows),tokens=packet['tokens'],sha=packet['sha'],bytes=sizes))
            outputs.append((f'e/{p}{n}.json',dict(packet=raw,register=rows,notes=notes)))
        assert this==a.shift(n);views.extend(this)
        print('E',n,'events',len(views),'documents',i,flush=True)
    assert i==len(docs)==1545 and stats['prefixes']==268
    for p,index,o,h in seen:
        for k,v in h.items():assert a.net[p].card(k,index)==v
    check_e.verify_sources()
    verdict=check_e.verify_gold(views,docs)
    assert len({(v['project'],v['event']) for v in views})==42
    for name,v in outputs:save(name,v,write)
    packets={name:v for name,v in outputs}
    focus=packets['e/gw5.json']['packet']
    c=focus['objects']['S240422ed']
    assert [c[f][0] for f in ('area','kind','action','external')]==['272','Terrestrial','LOW','36871']
    assert c['area'][2:4]==['historical-only',['36240','36812']]
    assert all(word in fmt(focus['sources'][sid]) for sid,word in [('36240','Bilby.offline0.multiorder.fits,0'),
             ('36240','272 deg2'),('36812','Terrestrial (93%)'),('36871','Swift UVOT')])
    assert all(g.links_at(len(g.trace))==g.links for g in a.net.values())
    result=dict(archive=i,rows=len(views),objects=42,measured=stats,adjudication=verdict,packages=entries,
            files=log.history,changes={p:g.cost for p,g in a.net.items()},pending_citations=sum(len(g.waiting) for g in a.net.values()),
            bytes_trace=sum(len(fmt(g.trace).encode()) for g in a.net.values()))
    save('E.json',result,write)
    print('E pass',stats,verdict['fields'],sum(e['tokens'] for e in entries))
    return dict(read_ms=start,intake_handoff_write_ms=cost,reference_fields_ms=rebuild_ms)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    write='--record' in sys.argv
    save('controls.json',controls(),write)
    print(run_e(write))
