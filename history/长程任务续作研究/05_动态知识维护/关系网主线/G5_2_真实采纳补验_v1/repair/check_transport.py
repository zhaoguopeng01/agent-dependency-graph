"""Only synthetic response fixtures. Never opens credentials, never modifies the real ledger."""
import io,sys,json,os,re,hashlib,contextlib,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'lab'),str(ROOT)]
import controlled as c
from host import call,shell,say,fp
from business import HIST,PARENT
from joint import verify_reader
from batch import freeze,sha
def main(stage,tag):
    assert __debug__ and re.fullmatch(r'[a-z0-9_]+',tag)
    pins=freeze()
    trial=dict(simulated=True,service_connections=0,model_calls=0,source=pins)
    old=sha(c.fee.LOG)
    original=json.loads((PARENT/'records/run2_d.json').read_bytes())
    inputs=[a['args'] for a in original['actions'] if a['tool']=='submit_revision']
    with tempfile.TemporaryDirectory() as temp:
        log=Path(temp)/'mock'
        log.write_bytes(c.PREV.read_bytes())
        def bridge(fake,buf):
            assert fake is None and data
            item=data.pop(0)
            body=json.loads(buf)
            assert body['model']==c.MODEL and body['reasoning']['effort']=='medium'
            if item.get('name')=='exec_command' and json.loads(item['arguments'])['cmd'].startswith('cat'):
                assert 'Command blocked by PreToolUse hook' in str(body['input'])
            n=len(c.listed(log))
            return {},dict(status='completed',model=c.MODEL,id=f'resp_mock_{n}',service_tier='default',
                   usage=dict(input_tokens=10000,output_tokens=120,total_tokens=10120,input_tokens_details=dict(cached_tokens=2000),
                              output_tokens_details=dict(reasoning_tokens=50)),output=[item])
        with patch.object(c.fee,'LOG',log),patch.object(c.fee,'send',side_effect=bridge),patch.object(c.fee,'key',side_effect=AssertionError('API disabled')):
            prev=[]
            for a in 'AD':
                l=c.ReadOnlyLab(stage,a,label='mock-corrected-transport')
                data=[call('read_public',dict(files=[])),call('read_public',dict(files=[HIST])),shell('rg --files evidence'),shell('cat evidence/actor.txt')]
                for x in inputs:
                    data.extend([call('read_public',dict(files=[])),call('submit_revision',x)])
                data.append(say('End.'))
                with contextlib.redirect_stdout(io.StringIO()):
                    c.operate(l,'tag',c.transport(None),paid=True)
                r=l.r
                assert not data and r['cleanup'] and r['submitted_all'] and r['records']==inputs
                ver=verify_reader(r)
                assert ver['denied']==ver['approved']==1
                rows=r['requests'][r['main_from']:]
                for j,x in enumerate(rows):
                    events=[z for z in c.listed(log) if z['id']==x['billing_id']]
                    h,u=events
                    assert h['sha']==x['forward']['wire_sha'] and u['usage']==x['usage']
                    assert h['index']==u['index']==j+(3 if a=='A' else 0) and h['arm']==u['arm']==a
                cur=[x['common_hash'] for x in rows]
                assert not prev or cur==prev
                prev=cur
                trial[a]=dict(cleanup=r['cleanup'],requests=len(rows),statuses=[d['denied'] for d in r['reader']['commands']],
                              operations=len(r['records']),initial=r['reader']['profile'],normalized_requests=cur)
                print(a,'mock',len(cur),len(r['records']),flush=True)
            assert trial['A']==trial['D']
            assert c.fee.tally(c.listed(log))['attempts']==33
    assert freeze()==pins and sha(c.fee.LOG)==old
    trial['actual_ledger_unchanged']=True
    with (ROOT/'proof/06'/(tag+'.json')).open('x') as f:json.dump(trial,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main(*sys.argv[1:])

