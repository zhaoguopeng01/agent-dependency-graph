"""Recompute the transition oracle from frozen G5.1 and previous receipts. No servers."""
import json,sys,hashlib,statistics as stats,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'G5_1_Codex接入_v1'
sys.path[:0]=[str(ROOT),str(OLD)]
from inspect_pair import compare,audit,record
from scope_v2 import validate
from worker_r1 import Revision
from safe import sha
if not __debug__:raise RuntimeError('checks require assertions')
def checksum(path):
    p=ROOT/path
    for ln in p.read_text().splitlines():
        expected,f=ln.split('  ',1)
        assert sha(p.parent/f)==expected,f
def receipt(name):
    x=record(name)
    audit(x)
    assert x['runner']==sha(ROOT/'experiment.py')
    key={'release':'official','base':'base','A':'research','D':'research'}[x['arm']]
    assert x['isolation']['binary']==json.loads((ROOT/'binaries.json').read_bytes())[key]
    return x
def control():
    for f in ['boundary.sha256','step1.sha256','step2.sha256','../G5_1_v1/SHA256SUMS','../G5_1_Codex接入_v1/SHA256SUMS']:checksum(f)
    for name in ['p1_plugin_base','p1_plugin_release','p1_memory_base','p1_memory_release','p2_memory_A','p2_memory_D','p2_guard_D']:receipt(name)
    for t in ['plugin','memory']:compare('p1_'+t+'_release','p1_'+t+'_base')
    compare('p1_memory_base','p2_memory_A')
    guard=receipt('p2_guard_D')
    assert [x['fake_user'] for x in guard['requests']]==[1,1]
    assert [x['fake_tool'] for x in guard['requests']]==[0,1]
    assert [v[1] for v in guard['requests'][1]['views']]==['G51_unverified state=hold authorization=none']
    assert len(guard['feed'])==1 and guard['feed'][0]['frame']['call']=='c_0'
    assert all(not x['views'] for x in receipt('p2_memory_D')['requests'])
    validate()
    print('PASS positive memory control and wrong-call guard, quoted text intact')

def metrics(t):
    compare('p2_'+t+'_A','p2_'+t+'_D')
    if t=='plugin':compare('p1_plugin_base','p2_plugin_A')
    a,d=[receipt('p2_'+t+'_'+k) for k in ('A','D')]
    prev=json.loads((OLD/('r1_'+t+'_D-probe.json')).read_bytes())
    assert not a['feed'] and d['commands']==prev['commands']
    assert len(d['feed'])==len(prev['hooks'])==len(d['commands'])
    assert len(d['history'])==len(prev['history'])
    assert not d['requests'][0]['views']
    oldbytes=0;oldcount=0;newbytes=0;newcount=0;active=None;updates=[];carry=[];anchors=[]
    engine=Revision(t)
    commits=0
    for i,(h,p) in enumerate(zip(d['feed'],prev['hooks'])):
        cur=d['requests'][i+1];r=h['record']
        assert h['frame']['thread']==d['thread'] and h['frame']['turn']==d['turn']
        assert h['frame']['call']==cur['outputs'][-1][0]=='c_'+str(i)
        assert d['requests'][i]['t']<h['t']<=h['done']<cur['t']
        assert d['history'][i]['visible_hashes']==prev['history'][i]['visible_hashes']
        assert r['frame']==p['record']['frame'] and h['frame']['queue']==r['frame']['published']
        marker,replay=engine.handle(r['frame'])
        assert marker==p['returned']==h['new']
        assert r['authorized'] is False
        for k,v in replay.items():
            if k not in ('microseconds','adapter_us'):assert v==r[k]==p['record'][k],(i,k)
        commits+=int(r['restored'])
        if marker is not None:
            active=marker;updates.append(i)
            anchor=h['frame']['call']
        elif active:carry.append(i)
        assert not cur['extra_g']
        if active:
            assert h['views']==[dict(anchor=anchor,text=active)]
            assert [s[1] for s in cur['views']]==[active],(i,cur['views'])
            index=cur['views'][0][0]
            assert cur['non_g'][index-1][0]=='function_call_output'
            assert cur['outputs'][sum(x[0]=='function_call_output' for x in cur['non_g'][:index])-1][0]==anchor
            newcount+=1;newbytes+=len(active.encode());anchors.append(index)
        else:assert not cur['views'] and not h['views']
        for q in prev['requests'][i+1]['markers']:
            oldbytes+=len(prev['hooks'][q['hook']]['returned'].encode());oldcount+=1
    assert updates==([4,7,8,9,13,14] if t=='plugin' else [4,8,9,10,11,12])
    def latency(o):
        ev=[e for e in o['rpc'] if e['method']=='item/completed' and e['kind']=='commandExecution']
        assert len(ev)==len(o['requests'])-1
        return [(q['t']-e['t'])/1e6 for e,q in zip(ev,o['requests'][1:])]
    def vol(x):return sum(q['body_bytes'] for q in x['requests'])
    return dict(track=t,requests_each=len(a['requests']),tools_each=len(d['feed']),updates=updates,carry=carry,restores=commits,
        old_instances=oldcount,instances=newcount,stale=0,old_view_bytes=oldbytes,view_bytes=newbytes,
        old_A=vol(json.loads((OLD/('r1_'+t+'_A.json')).read_bytes())),old_D=vol(prev),A_bytes=vol(a),D_bytes=vol(d),
        contribution_bytes=sum(q['view_enclosed_bytes'] for q in d['requests']),
        vault=d['feed'][-1]['record']['vault_bytes'],anchor_positions=anchors,
        gross_ms={x['arm']:(x['requests'][-1]['t']-x['requests'][0]['t'])/1e6 for x in [a,d]},
        A_ms=latency(a),D_ms=latency(d),prior_ms=latency(prev),
        engine_ms=[h['record']['microseconds']/1000 for h in d['feed']],
        adapter_ms=[(h['done']-h['t'])/1e6 for h in d['feed']])

def overall():
    control()
    for f in ('native.sha256','first.sha256'):checksum(f)
    result={t:metrics(t) for t in ('plugin','tag')}
    summary={}
    for k in ('requests_each','tools_each','old_instances','instances','old_view_bytes','view_bytes','old_A','old_D','A_bytes','D_bytes','contribution_bytes','restores'):
        summary[k]=sum(pair[k] for pair in result.values())
    assert (summary['old_instances'],summary['instances'],summary['old_view_bytes'],summary['view_bytes'])==(77,23,17876,5309)
    assert summary['D_bytes']-summary['A_bytes']==summary['contribution_bytes']
    for key in ['A_ms','D_ms','prior_ms','engine_ms','adapter_ms']:
        combined=result['plugin'][key]+result['tag'][key]
        summary[key]={fn.__name__:round(fn(combined),5) for fn in (stats.median,min,max,sum)}
    summary['extra_old']=summary['old_D']-summary['old_A']
    summary['extra_current']=summary['D_bytes']-summary['A_bytes']
    summary['delta_reduction_pct']=round(100*(1-summary['extra_current']/summary['extra_old']),3)
    summary['total_reduction_pct']=round(100*(1-summary['D_bytes']/summary['old_D']),3)
    summary['d_vs_a_pct']=round(100*(summary['D_bytes']/summary['A_bytes']-1),3)
    summary['text_reduction_pct']=round(100*(1-summary['view_bytes']/summary['old_view_bytes']),3)
    result['summary']=summary
    print(json.dumps(summary,ensure_ascii=False))
    return result
if __name__=='__main__':
    out=overall()
    if '--save' in sys.argv:
        with (ROOT/'metrics.json').open('x') as f:json.dump(out,f,indent=1)
    assert json.loads((ROOT/'metrics.json').read_bytes())==out
    if (ROOT/'SHA256SUMS').exists():checksum('SHA256SUMS')
    print('PASS all pairs, stale notification and continuity checks')
