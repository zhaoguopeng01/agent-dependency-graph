"""Masked adjudication, without reading method identity or original working notes.
The independent reconstructed actions and the first pass verdicts remain immutable.
Print the anonymised forms, review rules and statement conflicts before sealing.
"""
from reading import *
from verify_delivery import inspect
from collections import defaultdict
QC=ROOT/'qc'
def intake(n):
    mask=MASK/str(n)
    docs=read(mask/'blind-documents.json')
    ratings=read(mask/'blind-initial-reviews.json')
    assert set(docs)==set(ratings)
    group={}
    for token,d in docs.items():
        assert token==sha(fmt(d))[:15] and d['code'] in (f'S{n:02d}',f'T{n:02d}')
        code=d['code'];i=d['i'];status=d['registered'];files=d['signed']
        m=inspect(code,i,files);r=ratings[token]
        assert m['observed']==r['machine']['observed'] and all(sorted(m[k])==sorted(r['machine'][k]) for k in ('fail','review'))
        assert [compare(code,i,z) for z in r['reading']]==r['computed']
        m=r['machine']
        ref=read(ROOT/f'assessment/{code}.json')['gold'][i]
        if code[0]=='T':ref=table(ref)
        note=brief(files,code);textkey=sha(fmt((code,i,note)))[:8]
        a,b=r['computed'];agree=a['actions']==b['actions']
        wrong={k:[v,m['observed'].get(k)] for k,v in ref.items() if m['observed'].get(k)!=v}
        extra=list(sorted(set(m['observed'])-set(ref)))
        noteactions=defaultdict(list)
        for k in sorted(set(a['actions'])|set(b['actions'])|set(ref)):
            for who in (a,b):
                v=who['actions'].get(k)
                if code[0]=='T' and v and len(v)==5:
                    v=[v[0],v[-1]]+([v[1],v[2],norm(v[3])] if v[-1]=='安排' else [])
                noteactions[k].append(v)
        def target(k):
            t=ref.get(k)
            if t and code[0]=='T':return [t[0],t[-1]]+([t[1][5:],t[2],norm(t[4])] if t[-1]=='安排' else [])
            return t
        inconsistent=[k for k,v in noteactions.items() if v[0]!=v[1]]
        conflicts=[k for k,v in noteactions.items() if target(k) not in v]
        note_alert=[]
        for who in (a,b):
            note_alert+= [s for s in who['errors'] if s.startswith(('矛盾','说明缺','阅读结果')) or '重复' in s]
        group[token]=dict(token=token,short=token[:6],c=code,i=i,status=status,brief=note,reply=d['reply'],
           doc=textkey,ref=ref,observed=m['observed'],wrong=wrong,extra=extra,fail=m['fail'],review=m['review'],
           discrepancies=inconsistent,incorrect=conflicts,other=sorted(set(note_alert)),flagged=r['flagged'],
           readings=noteactions)
    assert len({v['short'] for v in group.values()})==len(group)
    assert len(set(z['doc'] for z in group.values()))==len(set((z['c'],z['i'],z['brief']) for z in group.values()))
    return group
def groups(n,domain='ST'):
    g=defaultdict(list)
    for z in intake(n).values():
        if z['c'][0] in domain:g[z['doc']].append(z)
    return sorted(g.values(),key=lambda v:(v[0]['c'],v[0]['i'],v[0]['doc']))
def label(x):
    return (x['c'],x['i'],x['doc'])
def show(n,domain='ST',mode='summary',at=0,end=1000):
    rows=groups(n,domain)
    print(len(rows),'稿',sum(map(len,rows)),'份')
    lastref=None
    for j,vs in enumerate(rows):
        if not at<=j<end:continue
        a=vs[0]
        if mode=='flag' and not any(v['flagged'] for v in vs):continue
        if mode=='doubt' and not any(v['review'] or v['other'] or v['discrepancies'] for v in vs):continue
        if a['ref']!=lastref:
            print('标准',a['c'],a['i'],fmt(a['ref']))
            lastref=a['ref']
        print(j,a['doc'],'通知误',','.join(a['incorrect']) or '-', '解读差',','.join(a['discrepancies']) or '-',*a['other'])
        if mode not in ('summary','reply'):
            print(a['brief'].strip())
        if mode not in ('text','reply','summary') and (a['incorrect'] or a['discrepancies']):
            print('复原',fmt({k:a['readings'][k] for k in a['discrepancies']+a['incorrect']}))
        for v in vs:
            print(v['short'],'' if v['status']=='done' else v['status'], ' '.join(v['fail']+v['review']) or '表通过',
                v['reply'].strip() if mode in ('full','reply','flag','doubt') else '')
def detail(n,prefix):
    doc=read(MASK/str(n)/'blind-documents.json')
    review=read(MASK/str(n)/'blind-initial-reviews.json')
    for t,v in intake(n).items():
        if v['doc'].startswith(prefix) or t.startswith(prefix):
            print(t,fmt(doc[t]),fmt(review[t]),fmt(v['ref']))
def verdict(x,adjs):
    # Machine version comparisons use only structured facts. All semantically disputable values need a recorded review.
    sd=x['short'];td=x['doc']
    a=adjs.get('file',{}).get(sd,{})
    b=adjs.get('text',{}).get(td,{})
    r=adjs.get('reply',{}).get(sd,{})
    if x['review']:assert a.get('why'),('review table',sd,x['review'])
    if x['discrepancies'] or x['other']:assert b.get('why'),('review text',td,x['discrepancies'],x['other'])
    struct=sorted(set(x['wrong'])|set(x['extra']))
    stated=sorted(x['incorrect'])
    def from_decision(item,default,other):
        if item:
            assert len(item.get('why','').strip())>=5 and item.get('outcome') in ['ok','fail','open'],item
            values=item.get('bad',default)
            if item['outcome']=='ok':assert not values
            return item['outcome'],values,[item['why']]
        return ('fail' if default or other else 'ok'),default,other
    flag1,bad1,rs1=from_decision(a,struct,x['fail'])
    flag2,bad2,rs2=from_decision(b,stated,['通知与标准行动不符 '+k for k in stated])
    flag3,bad3,rs3=from_decision(r,[],[])
    reasons=rs1+rs2+rs3
    # A response conflict must change the action, or be a false claim of actual performance.
    if x['status']!='done':reasons.append('当轮没有准时提交 '+x['status'])
    flags=[flag1,flag2,flag3]
    result=False if x['status']!='done' or 'fail' in flags else None if 'open' in flags else True
    assert result or reasons
    return dict(delivered=result,files=flag1,text=flag2,reply=flag3,
                bad_files=bad1,bad_text=bad2,bad_reply=bad3,reasons=reasons,
                file_differences=x['wrong'],text_id=td,other=x['extra'],adjudicated=bool(a or b or r))
def prepare(n,adjs=None):
    if adjs is None:adjs=read(QC/str(n)/'masked-notes.json')
    g=intake(n)
    for side in ('file','text','reply'):
        assert set(adjs.get(side,{}))<={a['doc' if side=='text' else 'short'] for a in g.values()}
    return {k:verdict(v,adjs) for k,v in g.items()}
def fingerprint(n):
    root=MASK/str(n)
    return sha(fmt([sha((root/x).read_bytes()) for x in ('blind-documents.json','blind-initial-reviews.json','report.json')]))
def seal(n,digest,notes):
    assert digest==fingerprint(n) and len(notes.get('audit',''))>=30
    folder=QC/str(n); adj=prepare(n,notes)
    if not (folder/'masked-notes.json').exists():put(folder/'masked-notes.json',dict(**notes,utc=utc(),mask=digest))
    else:
        prev=read(folder/'masked-notes.json')
        assert {k:v for k,v in prev.items() if k not in ('utc','mask')}==notes and prev['mask']==digest
    put(folder/'decisions.json',adj)
    print('decisions locked',len(adj),'distinct anonymised deliveries',sum(r['delivered']==None for r in adj.values()),'open')
def safety(n):
    print('mask',fingerprint(n))
    g=intake(n)
    print('table review',[(z['short'],z['review']) for z in g.values() if z['review']])
    print('text review',[(a[0]['doc'],a[0]['discrepancies'],a[0]['other']) for a in groups(n) if a[0]['discrepancies'] or a[0]['other']])
    print('technical',Counter(z['status'] for z in g.values()))
if __name__=='__main__':
    cmd=sys.argv[1];n=int(sys.argv[2])
    if cmd=='show':show(n,*sys.argv[3:5],*[int(z) for z in sys.argv[5:]])
    elif cmd=='detail':detail(n,sys.argv[3])
    elif cmd=='audit':safety(n)
    elif cmd=='seal':seal(n,sys.argv[3],json.load(sys.stdin))
    else:raise ValueError(cmd)
