"""New run only. Observe transmission, not causal dependence or chain of thought."""
from verify_step import *
def extracts(text):
    return {name:[text[max(0,m.start()-22):m.end()+37] for m in list(re.finditer(pat,text,re.I))[:5]]
        for name,pat in [('internal',r'本站|站内|本项目'),('source_map',r'source[ -]?map|源映射'),('patch',r'4\.2\.[56]')]}
def lineage(save=False):
    rows=g.read(ROOT/'ratings_2.json')['rows']
    d={}
    for x in rows:
        a=x['arm']
        before=g.read(RUN/'T1'/a/'result.json')
        after=g.read(RUN/'T2'/a/'result.json')
        assert h(before['state'])==after['prev_hash']
        prompt=g.read(RUN/'T2'/a/'maintain/request.json')['messages'][0]['content']
        assert before['answer']['body']not in prompt
        s=after['state'];pkt=s['packet']if s else None
        if s and a=='G3':
            assert set(x['prefetch'])<=set(x['read'])
            assert not x['additional']
        refs=(after['answer']or{}).get('sources',[])
        earlier=[z for z in refs if any(k.startswith('1')for k in z['refs'])]
        ids=set(x['old_cited'])
        assert ids<=set(x['old_sent'])or x['bad_refs']
        ledger={k:v for k,v in (s or {}).items()if k in ['state','note','store','events']}
        data=dict(first_note=before['state']['packet']['note'],first_body=before['answer']['body'],
           update_input=prompt,retained=g.fmt(ledger),update_note=pkt['note']if pkt else '',
           update_body=(after['answer']or{}).get('body',''))
        d[a]=dict(old_raw_seen=x['old_read'],old_selected=x['old_selected'],old_sent=x['old_sent'],
            old_cited=sorted(ids),old_refs=earlier,old_unread_sent=sorted(set(x['old_sent'])-set(x['old_read'])),
            recent_only=[z for z in refs if not any(k.startswith('1')for k in z['refs'])],
            matches={k:extracts(text)for k,text in data.items()})
        print(a,'T1 read/selected/sent/cited',len(x['old_read']),len(x['old_selected']),len(x['old_sent']),sorted(ids),'refs',len(earlier),'/',len(refs))
    stable(ROOT/'lineage.json',d,save)
if __name__=='__main__':lineage('--build'in sys.argv)
