"""Post-hoc descriptive checks only. Never calls a model or modifies runs."""
import ast
from assess import *
def snippets(body):
    out=[]
    for b in re.finditer(r'^\x60{3}(?:python|py)[^\n]*\n(.*?)^\x60{3}',body,re.M|re.S|re.I):
        x=dict(start=body[:b.start(1)].count('\n')+1,ok=True)
        try:ast.parse(b.group(1))
        except SyntaxError as er:
            x.update(ok=False,detail=str(er),line=x['start']+er.lineno-1)
        out.append(x)
    return out
def sums(bills):
    out={k:sum(x[k]for x in bills) for k in ['input','output','reason','cached','wall','retries']}
    out.update(n=len(bills),tokens=cap(bills))
    out['wall']=round(out['wall'],2)
    return out
def inspect_stage(i):
    tr=g.read(P/f'trace_{i}.json')
    main=g.read(P/f'ratings_{i}.json')['rows']
    extra=g.read(S/f'ratings_{i}.json')['rows']
    stage={}
    for a in ORDER:
        p=g.read(RUN/f'T{i}'/a/'result.json')
        u=g.read(S/f'T{i}'/a/'result.json')
        m_=next(r for r in main if r['arm']==a)
        e=next(r for r in extra if r['arm']==a)
        d=tr['arms'][a]
        docs=p['state']['packet']['docs'] if p['state']else []
        ans=u['answer'] or dict(used=[],sources=[],body='')
        ids={z['id']for z in docs}
        old=lambda ks:sorted(x for x in set(ks) if i==2 and x.startswith('1'))
        curr={x['text']:x['id']for x in docs if x['id'].startswith(str(i))}
        twins={x['id']:curr[x['text']] for x in docs if x['id']in old(ids) and x['text']in curr}
        cited=set(k for z in ans['sources']for k in z['refs'])
        assert e['missing']==sorted((set(ans['used'])|cited)-ids)
        assert len(ids)==len(docs)
        assert e['all']==p['total']+u['total']
        stage[a]=dict(main=sums(p['bills']),supplement=sums(u['bills']),combined=e['all'],
            maint=m_['maint'],reader=m_['reader']+e['amount'],packet=m_['packet'],documents=d['doc_only'],
            excess=d['over'],state_tokens=count({k:v for k,v in p['state'].items()if k not in ['archive','packet']}) if p['state']else None,
            maint_peak_input=max(x['input']for x in p['bills']if x['part']!='reader'),reader_input=sum(x['input']for x in u['bills']+p['bills']if x['part']=='reader'),
            non_archive_fields_bytes=len(g.fmt({k:v for k,v in p['state'].items()if k not in ['archive','packet']}).encode())if p['state']else None,
            state_file_bytes=len(g.fmt(p['state']).encode())if p['state']else None,num_docs=len(ids),cited=len(cited),stated_used=len(set(ans['used'])),
            claims=e['refs'],claims_in_packet=e['grounded'],missing=e['missing'],
            old_read=d['old_read'],old_selected=d['old_candidate'],old_used=old(ans['used']),old_in_citations=old(cited),
            strict_duplicate_in_packet=twins,selected_but_not_used=sorted(ids-set(ans['used'])),
            V=m_['V'],A=m_['A'],uncapped_V=m_['nativeV'],uncapped_A=e['score'],
            code=snippets(ans['body']),size=u['size'],kind=u['kind'])
    return stage
def summary(save):
    rows={f'T{i}':inspect_stage(i) for i in [1,2]}
    for t,rr in rows.items():
        print(t)
        for a,x in rr.items():
            print(a,*(x[k]for k in ['maint','reader','combined','packet','documents','num_docs','stated_used','cited','claims','old_used','old_in_citations','strict_duplicate_in_packet','code']))
        print('totals', {k:sum(x[k]for x in rr.values())for k in ['maint','reader','combined','claims','claims_in_packet','V','A','uncapped_V','uncapped_A']})
    stable(P/'measures.json',rows,save)
if __name__=='__main__':summary('--build'in sys.argv)
