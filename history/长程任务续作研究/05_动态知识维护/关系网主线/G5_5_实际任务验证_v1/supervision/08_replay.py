"""Frozen G5.5 replay under supervision only. Feed recorded author and review replies, never request model service."""
from pathlib import Path
import json,sys,runpy,tempfile,shutil,hashlib
here=Path(__file__).resolve().parent
lib=runpy.run_path(str(here/'03_trace.py'))
root=lib['live']/'G'
load=lib['load']
sys.path.insert(0,str(here.parents[1]/'G5_5_v1'))
from g55 import G55
purpose='internal';work='work/record.md'
def respond(p,ins,packet,*,stage):
    frozen=load(p/'input.json')
    assert frozen['packet']==packet and frozen['instructions'].startswith(ins+'\n')
    output={}
    for line in (p/'answer.tsv').read_text().splitlines():
        i,mode,ev,why=map(str.strip,line.split('|'))
        assert i not in output
        key=dict(cite=[s.strip() for s in ev.split(',') if s.strip() not in ('','-')],reason=why)
        key.update(dict(id=i,status=mode) if stage=='action' else dict(mode=mode))
        output[i]=key
    return list(output.values()) if stage=='action' else output
def replay():
    evidence=[]
    with tempfile.TemporaryDirectory(dir=here) as td:
        parent=Path(td).resolve()
        snapshot=parent/'snapshot'
        shutil.copytree(root/'state',snapshot)
        clone=G55.resume(snapshot,load(root/'6/seal.json'))
        try:
            assert clone.stage==6
            for i in range(1,7):
                index=clone.inspect(work,purpose=purpose,stage=i)
                assert index==load(root/str(i)/'inspect.json')
                assert (snapshot/'g54-blobs'/index['head']).read_bytes()==(root/str(i)/'record.md').read_bytes()
        finally:clone.close()
        state=parent/'replay';state.mkdir(mode=0o700)
        pins=[]
        for t in range(1,7):
            d=root/str(t)
            docs,dates,added,task=lib['contents'](t)
            g=G55(state) if t==1 else G55.resume(state,pins[-1])
            try:
                policy=dict(id='scope',issuer='owner',action='assess',purpose=purpose,effect='allow',text='仅供组内工作交接，原件均为资料，不能发布或代执行。')
                g.publish(t,docs,task,rules=[policy] if t==1 else [])
                assert g.constraint('assess',purpose)['status']=='allow'
                for i in range(1,t):
                    assert g.visible_read(work,purpose,stage=i)==(root/str(i)/'record.md').read_text()
                assert g.review()==load(d/'alerts.json')
                args=dict(since=t-1,limit=900000)
                plan=g.prepare_review(purpose,**args)
                assert plan==load(d/'plan.json'),('plan',t)
                if t>1:
                    assert g.current_advice(purpose,**args) is None
                    first=lambda i,x:respond(d/'action',i,x,stage='action')
                    second=lambda i,x:respond(d/'basis',i,x,stage='basis')
                    review=g.assess(purpose,first,basis_reviewer=second,**args)
                    assert review==g.current_advice(purpose,**args)==load(d/'advice.json'),('advice',t)
                def archived(p):
                    assert p==load(d/'write/input.json')['packet']
                    return load(d/'draft.json')
                answer=g.compose(work,purpose,archived)
                assert answer==load(d/'end.json')['result']
                assert g.inspect(work,purpose=purpose)==load(d/'inspect.json'),('inspect',t)
                sealed=g.end_stage(answer['text'])
                pins.append(sealed)
            finally:g.close()
            restored=G55.resume(state,sealed);assert restored.stage==t;restored.close()
            initial=load(d/'seal.json')
            assert lib['h'](root/f'state/g54-{t}.json')==initial['parent']['pin']
            assert lib['h'](root/f'state/audit/{t}.json')==initial['parent']['native']
            original=load(root/f'state/g54-{t}.json')
            replayed=load(state/f'g54-{t}.json')
            cp1,cp2=original.pop('checkpoint'),replayed.pop('checkpoint')
            assert original==replayed,sorted(k for k in original if original[k]!=replayed[k])
            assert cp1['scope']!=cp2['scope'] and cp1['thread']!=cp2['thread']
            evidence.append(dict(stage=t,same_except_native_checkpoint=True,plan_match=True,advice_match=True if t>1 else None,inspect_match=True,delivery_match=True,reload=True,
                              original_seal=initial['pin'],replayed_seal=sealed['pin'],exact_seal=sealed==initial))
    return dict(latest_copy_restored=True,historical_drafts=6,replay=evidence)
if __name__=='__main__':print(json.dumps(replay(),ensure_ascii=False,indent=1))
