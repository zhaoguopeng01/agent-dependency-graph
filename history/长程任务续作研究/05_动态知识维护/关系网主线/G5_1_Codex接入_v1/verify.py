"""Offline recheck. No Codex launches, no network, no hidden prompts."""
import hashlib,json,statistics,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from worker import Engine
from worker_r1 import Revision
from isolate import sha,PIN
from local_r1 import steps,READ,FAIL
if not __debug__:raise SystemExit("checks require assertions")
def read(name):return json.loads((ROOT/name).read_bytes())
def checksum(name):
    f=ROOT/name
    for line in f.read_text().splitlines():
        h,p=line.split('  ',1)
        assert sha(f.parent/p)==h,(name,p)
def md(data):return hashlib.sha256((data+'\n').encode()).hexdigest()
def valid(r):
    assert r['cleaned'] and r['subprocess_exit']==0 and not r['auth'] and not r['auth_file_created']
    assert r['isolation']['binary']==PIN and r['isolation']['version']=='0.179.0'
    assert all(r['isolation'][k] for k in ['deny_user_read','deny_other_listener','write_inside','deny_sibling_write','deny_sibling_read'])
    for f,h in r['source'].items():assert h==sha(ROOT/f)
    assert r['rpc'][0]['method']=='turn/started' and r['rpc'][-1]['method']=='turn/completed'
    assert r['rpc'][0]['tid']==r['rpc'][-1]['tid']==r['turn']
    assert r['rpc'][-1]['status']=='completed'
    for m in ['turn/started','turn/completed']:assert sum(e['method']==m for e in r['rpc'])==1
    assert not any(e['method'] in ('error','model/rerouted') for e in r['rpc'])
    assert sum(e['method']=='item/completed' and e['kind']=='userMessage' for e in r['rpc'])==1
    assert all(e['tid'] in (None,r['turn']) for e in r['rpc'])
    assert all(x['model']=='gpt-5.4' and x['tool']=='exec_command' for x in r['requests'])
    assert len(r['requests'])==len(r['commands'])+1
    assert all(not x['any_evidence'] for x in r['requests'][:1])
    assert len(set(x['body_digest'] for x in r['requests']))==len(r['requests'])
def check_pair(name,expected):
    a,d=map(read,[name+'A.json',name+'D-probe.json'])
    for r in (a,d):valid(r)
    assert a['thread']!=d['thread'] and a['turn']!=d['turn']
    assert not a['hooks'] and not any(x['any_evidence'] for x in a['requests'])
    assert a['commands']==d['commands']
    assert len(d['hooks'])==len(d['commands'])
    assert d['hook_trust']['enabled'] and d['hook_trust']['trustStatus']=='trusted'
    assert [h['index'] for h in d['hooks'] if h['returned']]==expected
    for i,(x,y) in enumerate(zip(a['requests'],d['requests'])):
        assert x['tool_names']==y['tool_names'] and x['user_messages']==y['user_messages']
        assert len(x['outputs'])==len(y['outputs'])==i
        assert [q['hook'] for q in y['markers']]==[j for j in expected if j<i]
        assert y['any_evidence']==bool(y['markers'])
        assert all(q['role']=='developer' and q['type']=='message' for q in y['markers'])
        for j,(p,q) in enumerate(zip(x['outputs'],y['outputs'])):
            assert p['call']==q['call']=='c_'+str(j)
            assert p['tail'].split('Output:\n')[-1]==q['tail'].split('Output:\n')[-1]==d['hooks'][j]['observed']
    def items(r):return [e for e in r['rpc'] if e['method']=='item/completed' and e['kind']=='commandExecution']
    begin=[e for e in d['rpc'] if e['method']=='hook/started']
    end=[e for e in d['rpc'] if e['method']=='hook/completed']
    assert len(begin)==len(end)==len(items(a))==len(items(d))==len(d['hooks'])
    for i,h in enumerate(d['hooks']):
        assert h['tool_id']=='c_'+str(i) and h['type']=='Bash'
        assert items(a)[i]['exit']==items(d)[i]['exit']==int(d['commands'][i]==FAIL)
        assert end[i]['status']=='completed'
        assert d['requests'][i]['t']<h['t']<=h['done']<d['requests'][i+1]['t']
        assert items(d)[i]['t']<=begin[i]['t']<=end[i]['t']<d['requests'][i+1]['t']
    if name=='smoke':
        assert d['requests'][1]['marker_present'] and d['hooks'][0]['observed']=='ready-one\n'
        return
    r1=name.startswith('r1')
    track=d['track']
    for r in (a,d):
        assert r['g51']==sha(ROOT.parent/'G5_1_v1/g51.py')
        assert r['adapter']==sha(ROOT/('local_r1.py' if r1 else 'local.py'))
        assert r['worker']==sha(ROOT/('worker_r1.py' if r1 else 'worker.py'))
    eng=Revision(track) if r1 else Engine(track)
    script=steps(track)
    assert d['commands']==[cmd for cmd,_ in script][:len(d['hooks'])]
    for i,h in enumerate(d['hooks']):
        record=h['record'];frame=record['frame']
        left,right=a['history'][i],d['history'][i]
        assert left['visible_hashes']==right['visible_hashes']
        files=right['visible_hashes']
        assert left['mutations']==right['mutations']==script[i][1]
        assert d['requests'][i]['t']<=right['t']<h['t']
        for k,v in frame['values'].items():
            assert (k not in files if v=='missing' else md(v)==files[k]),(i,k)
        if i==3:
            early='003-02.txt' if track=='plugin' else '003-03.txt'
            assert early in files and early not in frame['values'] and early not in record['pointers']
        # Files sampled just before a tool. Verify the effect of a tool write at the next boundary.
        offers=d['history'][i+1]['visible_hashes'] if d['commands'][i].endswith('> offer.txt') else files
        if frame['offer']:assert offers['offer.txt']==md(frame['offer'])
        else:assert 'offer.txt' not in offers
        assert frame['published']==(h['observed'].strip() if d['commands'][i]==READ else None)
        assert not record['authorized'] and record['version']=='G5.1'
        msg,rec=eng.handle(frame)
        assert msg==h['returned']
        for k,v in rec.items():
            if k not in ('microseconds','adapter_us'):assert v==record[k],(i,k)
        if msg:
            assert all(key+'@'+v[:10] in msg for key,v in record['pointers'].items())
            if r1:
                no=expected.index(i)+1
                assert msg.startswith(f'G51_v{no} supersedes=v{no-1} ')
                assert msg.endswith('authorization=none')
                if frame['offer']:assert offers['offer.txt'][:12] in msg
    if track=='plugin':
        assert [d['hooks'][j]['record']['result'] for j in expected]==(['noop','register_first','register_first','register_first','noop','register_first'] if r1 else ['noop','register_first','register_first'])
        assert not d['hooks'][6]['record']['steps']
        assert [d['hooks'][i]['record']['steps']['decision']['accepted'] for i in ([8,9,13,14] if r1 else [8,9])]==([False,True,False,True] if r1 else [False,True])
        if r1:
            assert [d['hooks'][i]['record']['verdict'] for i in expected]==['none','none','rejected','matched','rejected','matched']
            assert d['hooks'][12]['observed']=='noop_when_disabled\nregister_first\n'
        else:
            assert all(v['markers'][-1]['hook']==8 for v in d['requests'][10:]) and 'offer=rejected' in d['hooks'][8]['returned']
    else:
        assert [d['hooks'][j]['record']['result'] for j in expected]==['zero','sum_all','sum_one','hold','sum_one','zero']
        assert not any(d['hooks'][i]['record']['steps'] for i in (6,7))
        assert 'filter.txt' not in d['hooks'][4]['record']['pointers'] and 'filter.txt' in d['hooks'][8]['record']['pointers']
        assert 'actor.txt' not in d['history'][10]['visible_hashes']
    result={'tool_calls_each':len(d['hooks']),'requests_each':len(a['requests']),'first_following':len(expected),
            'new_hint_indices':expected,'no_new_hint':len(d['hooks'])-len(expected),
            'hint_instances_in_requests':sum(len(x['markers']) for x in d['requests']),
            'new_hint_bytes':sum(len(h['returned'].encode()) for h in d['hooks'] if h['returned']),
            'cumulative_extra_request_bytes':sum(y['body_bytes']-x['body_bytes'] for x,y in zip(a['requests'],d['requests'])),
            'failed_tools_each':sum(x['exit']!=0 for x in items(a)),
            'graph_commits_restored':sum(h['record']['restored'] for h in d['hooks']),
            'final_vault_bytes':d['hooks'][-1]['record']['vault_bytes'],
            'retained_in_final_request':len(d['requests'][-1]['markers']),
            'hook_ms':[(e['t']-b['t'])/1e6 for b,e in zip(begin,end)],
            'tool_to_next_ms':[(r['t']-t['t'])/1e6 for t,r in zip(items(d),d['requests'][1:])],
            'A_tool_to_next_ms':[(r['t']-t['t'])/1e6 for t,r in zip(items(a),a['requests'][1:])],
            'g_ms':[h['record']['microseconds']/1000 for h in d['hooks']],
            'request_window_ms':{x['arm']:(x['requests'][-1]['t']-x['requests'][0]['t'])/1e6 for x in (a,d)}}
    return result
def main():
    for m in ['gate.sha256','stage1.sha256','stage2.sha256','batch1.sha256','r1.sha256','batch1r1.sha256',
              'nav/nav.sha256','navcheck/navcheck.sha256','../G5_1_v1/SHA256SUMS','../G5_任务与接入调研_v1/SHA256SUMS']:
        checksum(m)
    for path in ('nav/verify.py','navcheck/audit.py','trigger/verify.py'):
        subprocess.run([sys.executable,'-B',str(ROOT/path)],check=True,cwd=ROOT)
    check_pair('smoke',[0])
    stats={'original':check_pair('plugin_',[4,7,8]),'plugin':check_pair('r1_plugin_',[4,7,8,9,13,14]),
           'tag':check_pair('r1_tag_',[4,8,9,10,11,12])}
    for k in ['g_ms','hook_ms','tool_to_next_ms','A_tool_to_next_ms']:
        seq=stats['plugin'][k]+stats['tag'][k]
        stats[k]={key:round(fn(seq),4) for key,fn in [('median',statistics.median),('max',max),('sum',sum)]}
    s=ROOT/'metrics.json'
    if '--save' in sys.argv:
        with s.open('x') as f:json.dump(stats,f,indent=1);f.write('\n')
    if s.exists():assert stats==read('metrics.json')
    if (ROOT/'SHA256SUMS').exists():checksum('SHA256SUMS')
    print('Offline PASS, including reproduction of initial adapter miss. Final pairs 31 callbacks, 12 first-following receipts.')
if __name__=='__main__':main()
