"""Public specification, count and environment audit. Reads no test content or solution."""
from read_nav import *

CATS=('fail_to_pass','none_to_pass','pass_to_pass')
OUT=ROOT/'signals.json'
TOPICS={
    'library_user':r'(?:user.*librar|librar.*user)',
    'tag_genre':r'(?:genre|\btag(?:s|repo(?:sitory)?)?\b)',
    'plugin':r'plugin',
    'plugin_scope':r'(?:plugin.*(?:disabl|noop|no.op|unregist|initializ)|(?:disabl|noop|no.op|unregist|initializ).*plugin)',
    'album_move':r'(?:album.*(?:mov|annotat)|(?:mov|annotat).*album)',
}
SCOPE={
    'disabled':r'disabled|noop|no-op|Plugins\.Enabled',
    'ordering':r'before .*background|before .*compilation|all plugins .*registered',
    'plugins':r'unregisterPlugin|ScanPlugins|PluginList|LoadPlugin',
    'library_access':r'GetUserLibraries|SetUserLibraries|default_new_users|defaultNewUsers|libraryIds|user/.id./library',
    'restricted_stats':r'(?:tag|genre).*(?:aggregat|accessible|without library|library_tag)|(?:aggregat|accessible|without library|library_tag).*(?:genre|\btag)',
    'headless':r'headless',
    'field_name':r'SongCount|MediaFileCount',
    'path_name':r'name .*path (?:remains |is )?unchanged|watcher.*(?:restart|stop)|scan .*path',
}
def structure():
    plist=[k[len(REPO)+1:] for k in PARENT['sources'] if k.startswith(REPO+'/')]
    assert set(plist)<={'dependencies.csv','additional_dependencies.csv','selected_milestone_ids.txt','non-graded_milestone_ids.txt','milestones.csv'}
    y=parallel({k:BASE+k for k in plist})
    for k,v in y.items():assert sha(v)==PARENT['sources'][REPO+'/'+k]
    rows=lambda p:list(csv.DictReader(io.StringIO(y.get(p,b'').decode('utf-8-sig'))))
    names={r['id'] for r in rows('milestones.csv')}
    chosen=lambda p:{s.strip() for s in y.get(p,b'').decode('utf-8-sig').splitlines() if s.strip() and not s.startswith('#')}
    selected=(chosen('selected_milestone_ids.txt') or names)-chosen('non-graded_milestone_ids.txt')
    assert selected==set(IDS)
    edges=sorted([r['source_id'],r['target_id'],r['type'],r['strength'],p.split('.')[0]] for p in ('dependencies.csv','additional_dependencies.csv') for r in rows(p) if {r['source_id'],r['target_id']}<=selected)
    assert edges==sorted(PROJECT['edges'])
    return {k:sha(v) for k,v in y.items()}
def tags(rows):
    ts={v['test_id'] if isinstance(v,dict) else v for v in rows}
    assert all(isinstance(v,str) and v for v in ts)
    return ts
def score_hit(ids):
    return {'count':len(ids),'names_matching':{k:sum(bool(re.search(r,i,re.I)) for i in ids) for k,r in TOPICS.items()}}
def eligible():
    sl=saved('spec_index')['sources']
    frozen=saved('counts_navidrome')['counts']
    y=parallel({(k,c):BASE+f'test_results/{k}/{k}_{c}.json' for k in IDS for c in PROJECT['nodes'][k]['bytes']})
    prior={}
    tests={}
    for k in IDS:
        row=PROJECT['nodes'][k]
        p={'sha256':{}}
        for c,n in row['bytes'].items():
            b=y[k,c]
            assert len(b)==n
            p['sha256'][c]=sha(b)
        accepted={}
        invalid=json.loads(y.get((k,'filter_list'),b'{}'))
        cl=json.loads(y[k,'classification'])['stable_classification']
        for cat in CATS:
            vals=tags(cl.get(cat,[]))
            valid=vals-tags(invalid.get('invalid_'+cat,[]))
            p[cat]=[len(vals),len(valid)]
            accepted[cat]=valid
        assert p==frozen[k]
        impl=accepted[CATS[0]]|accepted[CATS[1]]
        keep=accepted[CATS[2]]
        assert not impl&keep and len(impl)==sum(p[t][1] for t in CATS[:2])
        prior[k]=(impl,keep)
        tests[k]={'original_counts':p,'impl':score_hit(impl),'retain':score_hit(keep)}
    # Longest path is only an index. Count a pair once per reachable ordered pair.
    links={(a,b) for a,b,*_ in PROJECT['edges']}
    reachable=set(links)
    for _ in IDS:
        reachable|={(a,d) for a,b in reachable for c,d in links if b==c}
    assert not any(a==b for a,b in reachable)
    cross=[{'from':a,'to':b,'direct':(a,b) in links,'prior_impl_now_retain':score_hit(prior[a][0]&prior[b][1])} for a,b in sorted(reachable)]
    specs=read_specs(IDS)
    index={}
    for k,lines in specs.items():
        info=sl[f'{REPO}/srs/{k}/SRS.md']
        assert len(lines)==info['lines']
        index[k]={**info,'anchors':{f:ns for f,r in SCOPE.items() if (ns:=[i for i,s in enumerate(lines,1) if re.search(r,s,re.I)])}}
    return {'public_test_labels':tests,'reuse_proxies':cross,'specs':index}
def dump(p,obj):
    if p.exists():
        assert obj==json.loads(p.read_bytes()), f'{p.name} changed, keep original'
    else:
        with p.open('x',encoding='utf-8') as stream:
            json.dump(obj,stream,sort_keys=True,indent=1,ensure_ascii=False)
            stream.write('\n')
def audit():
    result={'revision':REV,'repo':REPO,'metadata':structure(),'rules':{'counts':CATS,'topics':TOPICS,'scope':SCOPE},'edges':sorted(PROJECT['edges']),**eligible()}
    result['rules']['counts']=list(CATS)
    dump(OUT,result)
    for k,v in result['public_test_labels'].items():
        print(k,v['impl']['count'],v['retain']['count'], list(v['impl']['names_matching'].values()))
    for s in result['reuse_proxies']:
        if s['prior_impl_now_retain']['count']:
            print(s['from'][10:],s['to'][10:],s['prior_impl_now_retain']['count'],list(s['prior_impl_now_retain']['names_matching'].values()))
if __name__=='__main__':audit()
