"""Read-only evidence path audit. No artificial outcomes and no model calls."""
from shared_s import *
from state_s import locate_line,work_lines,aliases,claims_changed,match,numbers,refs
from collections import Counter
from retrieval_s import Desk
import re
def raw_rows(t,m):
    f=stage(t)/m
    return read(f/'state.json'),read(f/'handoff.json'),read(f/'pre_state.json')
def material_links(st,space):
    links={}
    for tx in st['trace']:
        for a,b,old,new in tx['links']:
            if a[0]!='claim' or b[0]!=space:continue
            ab=(a[1],b[1])
            assert links.get(ab)==old
            links[ab]=new
    return {i for i,v in links.items() if v}
def use_pairs(st):
    return {(a,k) for k,groups in st['rules'].items() for group in groups for a in group if a!=k}
def agenda(t):
    assert (P/'judge'/f'B{(t+1)//2}'/'comparison.json').exists()
    g,package,prior_commit=raw_rows(t,'G')
    h,flat,_=raw_rows(t,'H')
    previous=raw_rows(t-1,'G')[0] if t>1 else {'table':{},'rules':{},'trace':[]}
    report=package['review'];old=previous['table'];now=g['table']
    actual=history(t+1,'G')
    last,tables=recent(actual)
    older,old_draft=recent(history(t,'G'))
    # A failed receipt keeps the earlier registration. Do not rebind a newer table to the old file.
    bound=raw_rows(int(last[1:]),'G')[0] if last else {'table':{},'trace':[]}
    lines=work_lines(actual)
    links=material_links(g,'draft/'+last)
    via_scan={(k,loc) for k,r in bound['table'].items() for loc,line in lines.items() if locate_line(line,r)}
    assert links==via_scan,(t,'binding mismatch',sorted(links^via_scan))
    mechanism=Counter()
    for k,loc in links:
        r=bound['table'][k];x=lines[loc]
        by_name=match(x,aliases(r));by_ref=bool(numbers(x)&set(r['pins']))
        assert by_name or by_ref
        mechanism['both' if by_name and by_ref else 'ref_only' if by_ref else 'name_only']+=1
    deps,first=use_pairs(g),use_pairs(previous)
    assert deps<=material_links(g,'claim')
    changed={k for k,v in report['changed'].items() if k in old}
    flags=set(report['checked'])
    old_lines=work_lines(history(t,'G'));prev_links=material_links(previous,'draft/'+older)
    impacted={(k,b) for k,b in first if k in changed}
    candidate={(k,loc) for k,loc in prev_links if k in set(report['changed'])|flags}
    assert sorted({l for _,l in candidate})==report['via_graph']
    namedloc={l for k,l in candidate if k in changed}
    disproved=sorted(namedloc-set(report['prior_scan']))
    # Compare the current movement with exact subscription and full-scan alternatives.
    saved=previous.get('draft_namespace')=='draft/'+older and (not older or raw_rows(int(older[1:]),'G')[0]['table']==old)
    if saved: assert not disproved
    alert_uncovered=set(report['via_graph'])-set(report['prior_scan'])
    assert alert_uncovered==set(report['extra'])
    all_leaves={a for a,b in first}
    # Actual subscriptions at the next handoff only, no forced mutation or hypothetical rerun.
    nrows=sum(bool(g['rules'][k]) for k in g['rules'])
    pinned={k for k,r in now.items() if r['state']=='valid' and r['pins']}
    visible={k for k,r in now.items() if fmt([r[x] for x in ('key','state','scope','text','use','evidence')]) in package['active']}
    scan=set(report['prior_scan'])
    return dict(t=t,last=last,previous=older,records=len(now),used_status=dict(Counter(r['state'] for r in now.values())),
        valid_pinned=len(pinned),visible_ledger=len(visible),omitted_records=len(now)-len(visible),with_requirements=nrows,
        proof_pairs=len(deps),proof_origins=len({k for k,_ in deps}),old_proof_origins=len(all_leaves),
        changed_existing=sorted(changed),changed_new=sum(k not in old for k in report['changed']),
        changed_inherited_roots=sorted(all_leaves&changed),affected_old_pairs=sorted(impacted),
        changed_terminal_actions=sorted(flags),actual_new_issues=report['suspect'],
        last_public_lines=len([k for k in lines if '/notes.md#' not in k]),
        current_binding_pairs=len(links),bound_lines=len({l for k,l in links}),current_binding_type=dict(mechanism),
        bound_full_scan_equal=via_scan==links,current_source_draft_aligned=saved,prior_scan=len(scan),
        graph_lines=len(report['via_graph']),new_lines_beyond_scan=sorted(alert_uncovered),direct_not_covered=disproved,
        checks=dict(graph_table_is_flat=g['table']==h['table'],same_extraction=package['extraction']==flat['extraction'],
          same_request=package['opening']==flat['opening'] if package['opening'] or flat['opening'] else None,
          same_calls=[r['key'] for r in table(t,'G')['model']]==[r['key'] for r in table(t,'H')['model']],
          same_delivery=table(t,'G')['delivered']==table(t,'H')['delivered'] if table(t,'G')['delivered'] or table(t,'H')['delivered'] else None),
        state_volume=dict(G=(stage(t)/'G'/'state.json').stat().st_size,H=(stage(t)/'H'/'state.json').stat().st_size,
           trace=len(fmt(g['trace']).encode()),table=len(fmt(g['table']).encode()),rules=len(fmt(g['rules']).encode())))
if __name__=='__main__':
    assert sys.argv[1] in ('save','inspect','show')
    for j in range(1,int(sys.argv[2])*2+1):
        a=agenda(j)
        if sys.argv[1]!='show':check(P/'method'/f'lineage{j}.json',a,sys.argv[1]=='save')
        print(j,a['records'],a['visible_ledger'],a['proof_pairs'],a['changed_inherited_roots'],a['current_binding_pairs'],a['graph_lines'],a['prior_scan'],a['new_lines_beyond_scan'],a['checks'])
