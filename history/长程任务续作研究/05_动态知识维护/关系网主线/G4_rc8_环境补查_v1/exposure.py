"""Offline availability diagnostics. These are neither model requests nor target labels."""
from archive_screen import read,sha,P,E,save,tok
import re,sys
def measure():
    a=read(P/'档案核对.json');c=read(P/'challenge/sky_check.json')
    assert c['sha256']==sha((E/'data/asof.json').read_bytes())
    d={v['id']:v for v in read(E/'data/asof.json')}
    asks=read(P/'核对委托.json')
    full=[set(t['ids']) for t in c['batches']]
    included=[set(t['allow']) for t in a['windows']]
    delta=[z-(included[i-1] if i else set()) for i,z in enumerate(included)]
    assert all(u<=v for u,v in zip(delta,full)) and sum(map(len,full))==203
    raw=set.union(*full)
    def text(k):return d[k]['title']+'\n'+d[k]['body']
    def hit(r,pool):return sorted(k for k in pool if re.search(r,text(k),re.I))
    def length(keys):return sum(tok(d[k]['body']) for k in sorted(keys))
    def item(k):return '\n['+d[k]['utc']+' '+k+'] '+text(k)+'\n'
    assert set(hit(r'S240422ed|EP240426a\b',raw))==included[-1]
    assert not set(hit(r'AT\s*2024(?:'+'|'.join(a['name_hits'])+r')\b',raw))-included[-1]
    assert not set(hit(r'S240422ed|EP240426a\b',raw))-included[-1]
    assert all(hit('36298',w) for w in delta[3:])
    # Survey missing specific facts, not a claim that all semantic substitutes are excluded.
    probes=[
        (3,'hdl_short_pair','separated by <15 min','36273'),
        (3,'hdl_before_trigger',r'AT2024hdl\s*\|\s*Marginal','36285'),
        (4,'hfr_hfs_position',r'130\.266165','36298'),
        (4,'X61_depth',r'22\.46\s*\nDECam-z','36259'),
        (5,'hfq_report',r'9\.4 arcsec away from AT 2024hfq','36319'),
        (6,'hfr_withdrawal',r'measured an artifact','36402'),
        (6,'hfs_old_i',r'2460426\.582|20\.53 \+/- 0\.25','36328'),
        (6,'hfr_old_interpretation',r'AT2024hfr is likely somewhat brighter','36328')]
    # L2 sensitivity deliberately gives the latest individual team records, where relevant.
    stable=set('36236 36240 36243 36245'.split())
    extra={3:'36285',4:'36285 36297 36303',5:'36285 36303 36310 36319 36328',6:'36285 36303 36310 36319 36367'}
    events={}
    for t,k,p,original in probes:
        l1=full[t-1];l2=l1|stable|set(extra[t].split());l3=l2|full[t-2]
        assert l3<=set.union(*full[:t])
        assert hit(p,raw)==[original],(p,hit(p,raw))
        levels=[hit(p,z) for z in [l1,l2,l3,l3|{original}]]
        events[k]=dict(stage=t,raw=original,regex=p,relevant_supplements=sorted(l2-l1),
                       previous_public_interval=sorted(full[t-2]),hits=levels)
    assert events['hfs_old_i']['hits']==[[],[],[],['36328']]
    assert events['hfr_withdrawal']['hits'][0]==['36402']
    assert events['hdl_short_pair']['hits'][2]==['36273']
    assert not hit(r'AT\s*2024hf[rs]\b',full[4])
    assert hit(r'AT\s*2024hfs\b',raw)==['36298','36328','36402']
    rate=(20.61-19.69)/(2460428.551-2460426.590)
    assert round(rate,2)==0.47 and abs(20.71-20.53-0.18)<1e-6
    b=read(P/'training/measure.json');e=read(P/'training/dayend/index.json')['records']
    prep=read(P/'challenge/training_check.json');review=[]
    for i,u in enumerate(a['windows']):
        end=u['endUTC']
        def sample(keys):return tok(asks['A']+'\n截至 '+end+' UTC 日末。\n'+''.join(item(k) for k in sorted(keys,key=lambda k:d[k]['utc'])))
        old=included[i]-delta[i]
        refs=set(u['direct_number_hits']);ids=set(u['direct_name_hits'])
        assert (refs|ids)<=old
        assert length(included[i])==u['tokens'] and length(delta[i])==u['new_tokens']
        z=prep[i];assert z['day']==e[i]['day']==b[i]['day'] and z['commit']==e[i]['issue_sha']
        four=[]
        for f in z['files']:
            ref=z['commit'][:10]
            path='versions/'+ref+'_'+f+'.txt'
            if i==1 and f.endswith('slurm'):path='dayend/'+e[i]['end_sha'][:10]+'_'+f+'.txt'
            t=(P/'training'/path).read_text()
            assert tok(t)==z['files'][f];four.append('\n['+f+']\n'+t)
        review.append(dict(T=i+1,A_arrival=sorted(delta[i]),A_arrival_example=sample(delta[i]),
            A_with_direct_hits=sample(delta[i]|ids|refs),A_all_example=sample(included[i]),A_previous_public=sorted(delta[i-1]) if i else [],
            B_utc_end=e[i]['end_sha'],B_latest_four_example=tok(asks['B']+'\n截至 '+z['day']+' UTC 日末。\n'+''.join(four)),
            B_log_matches=z['lookup_excerpt_tokens']))
    return dict(examples={k:tok(v) for k,v in asks.items()},checks=events,periods=review)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable asserts')
    x=measure()
    save('可得性与读量.json',x,sys.argv[1:]==['--record'])
    print(x['examples'])
    for r in x['periods']:print(*[v for v in r.values() if type(v)==int])
    for k,v in x['checks'].items():print(k,v['hits'])

