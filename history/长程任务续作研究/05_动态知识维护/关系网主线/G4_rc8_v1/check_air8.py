"""Offline verifier. Do not route reference data to the adapter."""
from checks8 import *
from release8 import Releases,deliver
from adapt_air import F,rows,board,pin,pending,blank,apply,Replay
from checks.check_air import reference
def rebuild(prefix):
    """Flat, full prefix, no links, no previous snapshot. Same archived business semantics."""
    values={};proof={};stamps={}
    for e in prefix:
        t=e['type'];r=e['round'];sid=e['id']
        for p in e['scope']:
            b=(r+'/'+p,'board');l=(p,'live');q=(p,'todo');w=(b[0],'withdrawal')
            def setrow(key,v,refs):
                values[key]=v;proof[key]=sorted(set(refs));stamps[key]=[sid,e['utc']]
            def refs(k):return proof.get(k,[])
            b0=values.get(b);l0=values.get(l);q0=values.get(q)
            bv=board(e,p,b0)
            if t=='yank':setrow(w,True,refs(b)+[sid])
            if bv!=b0 or bv=='OUT' and p in e['excluded']:
                setrow(b,bv,refs(b)+[sid,r]+([e['amends']] if t=='fix' else []))
            lv=pin(e,p,bv,l0)
            if l0!=lv:setrow(l,lv,refs(b)+[sid]+(refs(l)+refs(w) if t=='yank' else []))
            qv=pending(e,p,bv,lv,q0)
            if q0!=qv:setrow(q,qv,refs(b)+[sid]+(refs(l)+refs(q) if t=='yank' or qv is None else []))
    return {k:[v,'valid' if v is not None else 'revoked',None,proof[k]]+stamps[k] for k,v in values.items()}

def check_packet(data,e,a):
    assert data['through']==e['utc'] and data['source']==e['id']
    assert data['objects'].keys()==e['candidates'].keys()
    links={}
    for sid,paths in data['links'].items():
        lines=a.bank.docs[sid]['body'].splitlines()
        for no,name,suffix in paths:
            assert lines[no-1]==data['prefix']+name+'/'+suffix
            links[sid,name]=suffix.rstrip('/')
    for name,(candidate,b,l,t) in data['objects'].items():
        assert links[e['round'],name]==candidate
        for entry in (b,l,t):
            if entry is None:continue
            refs,status,use,permit=data['groups'][entry[1]]
            assert set(refs)<=data['sources'].keys()
            for i in refs:
                if data['roles'][i][1] in ('open','announce','fix'):assert (i,name) in links
        if b[0]=='CHECK':
            assert data['groups'][b[1]][-1]=='pending'
            assert e['conflict'][name] in fmt(data['sources'][e['round']][3])
        if b[0]=='READY':assert '未证发布' in data['groups'][b[1]][2]
        if l and l[0]:
            v=l[0].split('/')[1]
            assert any(links.get((s,name))==v for s in data['groups'][l[1]][0])
    pending_visible={pkg:v[3][0] for pkg,v in data['objects'].items() if v[3] and v[3][0]}
    pending_visible.update({pkg:v[0] for pkg,v in data['other_pending'].items()})
    assert pending_visible==a.state['todo']
    for pkg,r in data['other_pending'].items():
        assert set(data['groups'][r[1]][0])<=data['sources'].keys()
    if e['id']=='F23976':
        assert links['F23976','fab']=='2.2.0rc1' and 'F23982' not in data['sources']
    if e['id']=='F24479':assert list(data['other_pending'])==['edge3']

def run_air(write=False):
    t=meter('mail')
    mails=list(rows())
    assert len(mails)==2847 and [x['ts'] for x in mails]==sorted(x['ts'] for x in mails)
    read=elapsed(t)
    work=Releases();actual=blank();prefix=[];captured=[];log=CommitLog();sizes=[];snapshot=[];seen=Counter()
    itr=work.receive(mails);flat=Replay();stats=Counter();cost=[0,0];check=[0,0];parts=[]
    def add(pair,start):
        for i,v in enumerate(elapsed(start)):pair[i]+=v
    while True:
        t=meter('step')
        e=next(itr,None)
        if e is None:add(cost,t);break
        i=len(prefix)+1;sid=e['id']
        patch=work.step(e)
        packet=work.packet(e)
        changes=deliver(packet,actual)
        files={k+'.json':fmt(v).encode() for k,v in actual.items()}
        sizes.append(record_files(log,'air',sid,packet,files))
        add(cost,t)
        assert actual==work.state and changes==patch and packet['tokens']<=16384
        data=check_evidence(packet,work.bank)
        check_packet(data,e,work)
        prefix.append(e)
        t=meter('flat replay')
        expected=rebuild(prefix)
        add(check,t)
        g=work.net
        got={k:view(v)+[v['event'],v['time']] for k,v in g.fields.items() if not k[1].startswith(PREFIX)}
        assert got==expected,(sid,[(k,got.get(k),expected.get(k)) for k in expected.keys()|got.keys() if got.get(k)!=expected.get(k)][:3])
        assert len(g.fields)==2*len(got)
        stats['compared']+=len(got)
        assert flat.step(e)==patch and flat.state==actual
        for c in work.changes:
            k=c['key']
            if k[1].startswith(PREFIX):continue
            card=g.card(k)
            assert card[:4]==expected[k][:4]
            if k[1]=='board':
                assert card[-1]==('pending' if card[0]=='CHECK' else 'valid')
            if k[1]=='todo' and card[0] is None:assert card[4]=='关闭该包待办'
            if k[1]=='live' and card[0] is None:assert card[-1]=='revoked'
            stats['sources_only']+=int(c['changes']==['sources'])
            snapshot.append((i,k,card))
        captured.append(dict(id=sid,round=e['round'],patch=patch))
        seen[e['type']]+=1
        parts.append(dict(id=sid,kind=e['type'],tokens=packet['tokens'],sha=packet['sha'],sources=len(data['sources']),
                    next_open=actual['todo'].copy(),standing=len(data['other_pending']),files_bytes=sizes[-1]))
        if i in (3,19,46,89,96):print('Air prefix',i,'same fields, sources and files',stats['compared'],flush=True)
        save('air/'+sid+'.json',dict(input=data,patch=changes),write)
    assert len(work.bank.docs)==2844 and len(work.bank.alias)==3
    assert len(prefix)==96 and seen['open']==27 and len(log.history)==96
    for i,k,row in snapshot:assert g.card(k,i)==row
    assert g.links_at(len(g.trace))==g.links
    # Existing independent business evaluator only after all proposals are frozen.
    audit=reference()
    gold=obj(F/'audit/ref/expect.json')
    assert captured==gold
    assert [x['id'] for x in captured]==[r['id'] for r in csv.DictReader((F/'eval/duties.csv').open(encoding='utf-8-sig'))]
    full=blank()
    for target,e,item,rec in zip(gold,prefix,parts,log.history,strict=True):
        p=target['patch']
        apply(full,p)
        assert full['todo']==item['next_open'] and rec['files']=={k+'.json':sha(fmt(v)) for k,v in full.items()}
        if e['type']!='open':
            changed={k.split('/')[-1] for f in p.values() for k in f}
            stats.update(changed=len(changed),unchanged=len(e['candidates'])-len(changed))
        if e['id']=='F23976':assert full['live']['fab'].endswith('/2.1.0') and full['todo']['fab'].endswith('/CHECK')
        if e['id']=='F23982':assert full['live']['fab'].endswith('/2.2.0') and 'fab' not in full['todo']
        if e['id']=='F24338':assert len(p['board'])==94 and set(full['todo'])=={'amazon','edge3'}
        if e['id']=='F24339':assert len(p['live'])==94 and set(full['todo'])=={'amazon','edge3'}
        if e['id']=='F24479':assert set(full['todo'])=={'edge3'}
        if e['id']=='F24661':assert 'edge3' not in full['todo']
    assert stats['changed']==1343 and stats['unchanged']==730
    assert full['todo']=={'redis':'F24752/OUT'}
    assert sum(v=='DRAFT' and k.startswith('F23349/') for k,v in full['board'].items())==48
    result=dict(mail=len(mails),unique=len(work.bank.docs),events=len(prefix),kinds=seen,operations=work.ops,
         changes=g.cost,bytes_trace=len(fmt(g.trace).encode()),measured=stats,history_checks=len(snapshot),audit=audit,
         packages=parts,files=log.history,final=full)
    save('Air.json',result,write)
    print('Air pass',stats,'counterfactual input tokens',sum(r['tokens'] for r in parts),'max',max(r['tokens'] for r in parts))
    return dict(read_ms=read,intake_handoff_write_ms=cost,reference_fields_ms=check)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    assert (OUT/'E.json').exists()
    print(run_air('--record' in sys.argv))
