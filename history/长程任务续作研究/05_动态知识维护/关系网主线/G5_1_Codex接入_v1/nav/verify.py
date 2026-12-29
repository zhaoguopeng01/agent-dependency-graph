"""Offline integrity checks. Does not refetch original URLs or execute any benchmark."""
from summarize import *
def main():
    assert __debug__, 'Run without -O'
    x=json.loads(OUT.read_bytes())
    e=json.loads((ROOT/'environment.json').read_bytes())
    assert x['revision']==REV==e['dataset_revision'] and RUNNER==e['runner_revision']
    assert len(e['public_tags_sample_only'])==3 and all(i[1]=='linux/amd64' for i in e['public_tags_sample_only'].values())
    assert x['repo']==REPO and x['edges']==sorted(PROJECT['edges']) and len(x['edges'])==9
    assert x['metadata']=={k[len(REPO)+1:]:v for k,v in PARENT['sources'].items() if k.startswith(REPO+'/')}
    assert x['rules']==dict(counts=list(CATS),topics=TOPICS,scope=SCOPE)
    assert len(IDS)==9 and set(x['public_test_labels'])==set(x['specs'])==set(IDS)
    assert all(r['graded'] for r in PROJECT['nodes'].values())
    for k in IDS:
        sr=x['specs'][k]
        assert {h:sr[h] for h in ['lines','sha256']}==saved('spec_index')['sources'][REPO+'/srs/'+k+'/SRS.md']
        assert all(0<i<=sr['lines'] for ns in sr['anchors'].values() for i in ns)
        row=x['public_test_labels'][k]
        o=row['original_counts']
        assert o==saved('counts_navidrome')['counts'][k]
        assert row['impl']['count']==o[CATS[0]][1]+o[CATS[1]][1]>0
        assert row['retain']['count']==o[CATS[2]][1]>0
    direct={(a,b) for a,b,*_ in x['edges']}
    reach=set(direct)
    for z in IDS:
        reach|={(a,b) for a in IDS for b in IDS if (a,z) in reach and (z,b) in reach}
    table={(r['from'],r['to']):r for r in x['reuse_proxies']}
    assert set(table)==reach and len(table)==len(x['reuse_proxies'])==26
    for (a,b),r in table.items():
        n=r['prior_impl_now_retain']['count']
        assert r['direct']==((a,b) in direct)
        assert 0<=n<=min(x['public_test_labels'][a]['impl']['count'],x['public_test_labels'][b]['retain']['count'])
    for a,b,n in [('002','003_sub-02',1),('001','003_sub-02',96),('003_sub-01','003_sub-03',240),('003_sub-01','003_sub-04',590),('003_sub-03','003_sub-04',395),('003_sub-02','003_sub-03',0),('003_sub-02','003_sub-04',0)]:
        assert table['milestone_'+a,'milestone_'+b]['prior_impl_now_retain']['count']==n
    assert ('milestone_002','milestone_003_sub-02') not in direct and ('milestone_003_sub-01','milestone_003_sub-03') not in direct
    print('PASS 9 nodes / 9 edges / 26 ordered pairs / 7 ID overlaps / 3 public architecture samples. No behavior or code execution asserted.')
if __name__=='__main__':main()
