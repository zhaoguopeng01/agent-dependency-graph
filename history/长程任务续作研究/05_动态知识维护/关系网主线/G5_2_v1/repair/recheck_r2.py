"""Independent of mutable in-memory model objects. Recompute from receipts only."""
from pathlib import Path
import json,sys,subprocess,re,collections,hashlib
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'r2'),str(H/'lab'),str(H/'repair'),str(H)]
from entry import code,CASES
from runtime52 import VERSION
from flow52 import get,fp,sha
import flow52,chain52,equal52,negatives52,witness52
import verify_lab
import audit_r1,analyze52
D=H/'proof/07'
C=H/'proof/03'
I=H/'independent'
def pinned():
    expected=code()
    for n in ('returned1','continuous1','continuous2'):
        files=get(D/(n+'_r2.json'))['pins']
        for k,x in files.items():
            src=(D/n/'before'/Path(k).name if k.startswith('r2/') else H/k)
            assert sha(src)==x,(n,k)
    assert get(D/'continuous1/failure.json')['failed'][0]['error']=='AssertionError'
    assert not (D/'continuous1_closed.json').exists()
    for label,mode in [('returned2','flow'),('continuous3','chain'),('continuous4','chain'),
                      ('equal2','equal'),('neg2','negative'),('final3','batch')]:
        p=get(D/(label+'_r2.json'))
        assert p==get(D/(label+'_closed.json'))==dict(mode=mode,pins=expected)
        if mode!='batch':
            assert get(D/label/'source.json')==(equal52.pin() if mode=='equal' else flow52.pins()),label
    assert get(D/'witness1/observed_pins.json')==witness52.sources()
    assert get(D/'witness1/source.json')==flow52.pins()
    assert get(D/'equal1/source.json')==equal52.pin()
    assert get(D/'linked1/source.json')==flow52.pins()
    assert get(D/'equal1/audit.json')==equal52.evaluate(D/'equal1')
    return fp(expected)

def independent():
    def recheck(label):
        name,stage=label.rsplit('_',1)
        called=subprocess.run([sys.executable,'-I','-B','independent/nl_r2_'+name+'.py'],cwd=H,check=True,capture_output=True)
        data=json.loads(called.stdout)
        ref=get(I/('nl_r2_'+label+'.json'))
        if name=='edges':
            def stable(v):
                if type(v)==dict:
                    r={}
                    for k,z in v.items():
                        if k in ('read_id','seal'):
                            assert re.fullmatch('[0-9a-f]{64}',z);r[k]='ephemeral'
                        elif k=='reads':
                            assert z and all(re.fullmatch('[0-9a-f]{64}',i) for i in z)
                            r[k]=len(z)
                        else:r[k]=stable(z)
                    return r
                if type(v)==list:return [stable(z) for z in v]
                return v
            assert stable(data)==stable(ref)
        else:
            assert data==ref,label
        return data
    changes=recheck('edges_4')
    for k,r in changes['changes'].items():
        if k in ('removed','paraphrased'):assert not r['links'] and not r['children']
        else:
            assert r['links'][0]['locations']==r['expected_locations'] and r['state']=='review'
            assert r['owner_without_parent'].startswith('rejected:') and r['children']
    for k,r in changes['parents'].items():
        assert r['state']==('verified' if k in ('one-branch','other') else 'changed')
    flags=recheck('boundary_3')['cases']
    assert not any(x['automatic'] for x in flags)
    assert [e['tracked'] for e in flags]==[False,True,True,True,False,False]
    events=recheck('chain_3')['cases']
    assert len(events)==21 and len({(e['event'],e['order']) for e in events})==21
    for t in events:
        assert t['first']['state']==t['second']['state'] and t['second']['targets']==[]
        assert (t['first']['visible_final']=='verified')==(t['event'] in ('branch','other'))
    loc=recheck('limit_2')
    old=get(I/'nl_r2_limit_1.json')['cases']
    assert sum(x['after']=='verified' and x['must_recheck'] for x in old)==4
    rows=loc['cases']
    assert [x['case'] for x in rows]==[x['case'] for x in old] and len(rows)==5
    assert all(x['before']=='verified' and x['after']=='changed' and x['output']!='verified'
               and not x['basis'] and not x['can_authorize'] for x in rows)
    assert sum(x['must_recheck'] for x in rows)==4 and loc['legacy']['location']==[[7,17,2]]
    return dict(positions=len(changes['changes']),parent_changes=len(changes['parents']),receipt_cases=len(flags),
                   three_draft_transitions=len(events),corrections=4,extra_review=1)
def check_projection(r):
    if not r.get('intake'):
        assert not r.get('v4r2')
        return (0,0)
    assert r['v4r2']['version']==VERSION and not r['v4r2']['missed']
    assert len(r['intake'])==len(r['feed'])
    events={x['id']:x for x in r['dynamic']}
    for signal in r['v4r2']['returned']:
        ev=events[signal['call']];req=r['requests'][signal['ordinal']]
        assert ev['ok'] and ev['tool']=='g_evidence' and ev['thread']==signal['reader']==req['metadata']['thread_id']
        assert ev['turn']==signal['turn']==req['metadata']['turn_id']
        assert ev['end']<=req['start'] and signal['request']==req['request']['input_hash']
        assert ev['id'] in req['request']['output_ids'] and signal['response']==fp(ev['result'])
        text=ev['result']['basis' if signal['mode']=='checked' else 'text']
        assert signal['returned']==fp(text) and signal['length']==len(text)
    n=0
    for v,q in zip(r['feed'],r['intake'],strict=True):
        assert q['thread']==v['thread'] and v['ns']<=q['when']<=v['end']
        if v['kind']!='normal':
            assert not v['snapshot']
            continue
        assert q['phase']==v['snapshot']['generation']
        n+=1
    return (n,len(r['feed'])-n)
def flows():
    outcome={};counts=collections.Counter()
    for label,fn in [('linked1',flow52.evaluate),('returned1',flow52.evaluate),('returned2',flow52.evaluate),
               ('continuous3',chain52.audit),('continuous4',chain52.audit),('witness1',witness52.audit)]:
        r=get(D/label/'D.json')
        assert fn(r)==get(D/label/'audit.json'),label
        if label in ('continuous3','continuous4','witness1','returned2'):
            x,y=check_projection(r)
            counts.update(linked_views=x,invalid=y)
        metrics=r.get('v4r2',{})
        outcome[label]=dict(record=sha(D/label/'D.json'),bytes_written=r['archive_cost']['bytes_written'],
              bytes_read=r['archive_cost']['bytes_read'],body_heads=[e['head'] for e in r['edits']],
              extra_count=len(metrics.get('obligations',[])),measured_ns=sum(metrics.get('timings',{}).values()))
    assert outcome['linked1']['body_heads']==outcome['returned2']['body_heads']==outcome['returned1']['body_heads']
    assert outcome['linked1']['extra_count']==0 and outcome['returned2']['extra_count']==1
    exact=get(D/'returned2/D.json')
    row=exact['v4r2']['obligations'][0]
    assert row['location']==[5,13] and row['binding']=='review' and row['call']==exact['linked']['readers'][1]['call']
    assert row['head']==exact['edits'][-1]['head'] and row['source']==exact['edits'][1]['head']
    assert not exact['edits'][-1]['certified']
    assert outcome['continuous3']['body_heads']==outcome['continuous4']['body_heads']==outcome['witness1']['body_heads']
    equal=equal52.evaluate(D/'equal2')
    assert equal==get(D/'equal2/audit.json')
    for name in ['plugin','tag']:
        a,b=[get(D/'equal2'/(k+name+'.json')) for k in 'AD']
        actions=lambda r:[(v['tool'],v['issued'],v['ok'],v['args'],v['result']) for v in r['dynamic'] if v['thread']==r['main_thread']]
        assert actions(a)==actions(b)
        assert [r['request']['nonmemory_tool_hash'] for r in a['requests'][a['main_from']:]]==[r['request']['nonmemory_tool_hash'] for r in b['requests'][b['main_from']:]]
        for event in b['requests'][b['main_from']:]:
            assert event['request']['views'][0].startswith('G52/1 source index generation='+str(event['phase'] or len(b['records']))+' ')
        x,y=check_projection(b);counts.update(equal_views=x,invalid=y)
    negative=negatives52.evaluate(D/'neg2')
    assert negative==get(D/'neg2/audit.json')
    for k in ['D','readerD']:
        x,y=check_projection(get(D/'neg2'/(k+'.json')));counts.update(negative_views=x,invalid=y)
    return dict(diagnostic=outcome,views=dict(counts),equal=equal,controls=negative,
           scope_chain=get(D/'continuous4/audit.json'),explicit_attempts=get(D/'witness1/audit.json'))
def full():
    p=pinned()
    checks=independent()
    extra=flows()
    tally=collections.Counter()
    for part,labels in CASES.items():
        for label in labels:
            d=get(C/('final3_'+part)/(label+'.json'))
            for r in (d['runs'] if label=='parity' else [d]):
                x,y=check_projection(r)
                tally.update(emitted=x,malformed_tests=y)
    data=analyze52.fixture('final3')
    prev=analyze52.fixture('final2')
    assert data['checks']['summary']==prev['checks']['summary']
    for name in ('tag','plugin'):
        for k in ('A','D'):
            new=data['tracks'][name][k];old=prev['tracks'][name][k]
            assert new['summary']==old['summary'] and new['grader_sha']==old['grader_sha']
    z=audit_r1.examine('final3')
    assert z['source_only']['overall']==get(H/'proof/05/settled/integrated.json')['source_only']['overall']
    return dict(implementation=p,corrections=checks,client=extra,views=dict(tally),qualification=data,
                general=z['source_only'],history=z['integrated'],paid_calls=0)
if __name__=='__main__':
    assert __debug__
    print(json.dumps(full(),ensure_ascii=False,indent=1))
