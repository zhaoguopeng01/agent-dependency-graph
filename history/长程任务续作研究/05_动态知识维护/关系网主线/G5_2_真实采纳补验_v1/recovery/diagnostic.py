"""Isolated, observational diagnostics on copies. No new model call, no new task.
No diagnostic result changes a submitted decision, a score or an admission.
"""
import sys,tempfile,json,os
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from collections import Counter
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import drive as run
from client import H,get,write,sha,fp,js,prior
import channel
from g52 import G52
from watch52 import FileWatch,digest_map
from business import HIST,PUBLIC_RULES,HANDOFF
from observe import public_data
def replay(doc,edit):
    """Exercise the unchanged adapter. Change copies of citations only for the
    named sensitivity condition. Run the same five releases even when there
    were only four submissions. End before a fifth commitment in that case."""
    original=deepcopy(doc['records'])
    settings={'recorded','remove_policy_only','remove_policy_add_note','remove_policy_wrong_value','remove_policy_omit_actor'}
    assert edit in settings
    g=G52(scope='public-operations')
    prev={HIST:PUBLIC_RULES['tag']+'\n'}
    lab=SimpleNamespace(g=g,r=dict(registered=[],admissions=[]),track='tag',expected_policy={HIST:fp(prev[HIST])})
    report=[]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp).resolve()
        f=FileWatch(path)
        last={}
        for i in range(6):
            fields=public_data(i) if i else prev
            assert digest_map(fields)==doc['published'][i]['manifest']
            for k in set(last)-set(fields):
                assert k=='actor.txt' and i==4
                (path/k).unlink()
            for k,b in fields.items():
                if b==last.get(k):continue
                p=path/k
                p.parent.mkdir(exist_ok=True)
                p.write_text(b)
            f.sync(g,release=i,pins=digest_map(fields))
            last=fields.copy()
            if not i:
                # Exchange files also have version identities. Preserve the two
                # real priming thread and turn IDs, without generating any text.
                seed=get(run.LIVE/'runD1/D.json')
                for meta,question in zip(seed['journals'],(HANDOFF,'Initialize this local project workspace for its next session.'),strict=True):
                    answer='Logged the public handover.'
                    assert fp(question)==meta['request_hash'] and fp(answer)==meta['answer_hash'] and not meta['receipts']
                    key=g.record_exchange(meta['thread'],meta['turn'],question,answer,share=meta['shared'],receipts=[])
                    assert g._heads[key]['body']==meta['body'] and g._head52('exchange',key)==meta['record']
                continue
            lab.version=i
            channel.Channel._typed(lab)
            registered=lab.r['registered'][-1]
            if doc['arm']=='D':
                frozen=doc['registered'][i-1]
                for key in ('stamp','sources','steps'):
                    assert registered[key]==frozen[key],(i,key,registered[key],frozen[key])
            row=dict(phase=i,prior_available=lab.r['next_consumer'][-1]['usable'],
                 inputs=registered['sources'],binding=registered['stamp'],
                 invalidated=registered['invalidated'],steps=registered['steps'])
            if i<=len(original):
                raw=deepcopy(original[i-1])
                if edit!='recorded':
                    assert raw['refs'].count(HIST)==1
                    raw['refs'].remove(HIST)
                if edit=='remove_policy_add_note':raw['refs'].append('note.txt')
                if edit=='remove_policy_wrong_value':raw['songCount']=77
                if edit=='remove_policy_omit_actor':raw['refs'].remove('actor.txt')
                if edit in ('recorded','remove_policy_only'):
                    assert all(raw[k]==original[i-1][k] for k in ['action','songCount','revision'])
                z=lab.run.commit(raw)
                lab.r['admissions'].append(z)
                reason=g.x['receipts'][z['receipt']]['reason']
                row.update(accepted=z['accepted'],correct_content=z['content_ok'],reason=reason,
                   candidate_refs=raw['refs'])
                if edit=='recorded' and doc['arm']=='D':
                    actual=doc['admissions'][i-1]
                    assert actual['accepted']==z['accepted'] and actual['stamp']==z['stamp']
                    assert sorted(z['inputs'])==actual['inputs']
            report.append(row)
    assert not path.exists() and original==doc['records']
    return report
def sensitivity(doc):
    out={mode:replay(doc,mode) for mode in ('recorded','remove_policy_only','remove_policy_add_note','remove_policy_wrong_value','remove_policy_omit_actor')}
    for k,records in out.items():
        assert len(records)==5
        for row in records:
            if 'accepted' not in row:continue
            assert row['correct_content']==(k!='remove_policy_wrong_value')
            assert row['accepted']==(k=='remove_policy_only')
        assert [q['phase'] for q in records if q['prior_available']]==([2] if k=='remove_policy_only' else [])
    return out

def transport_stats(doc):
    rows=doc['requests'][doc['main_from']:]
    event={c['id']:c for c in doc['dynamic']}
    blocks=[]
    for j,q in enumerate(rows,1):
        sizes=Counter()
        for t in q['request']['items']:
            kind=t['type']
            if kind in ('function_call','function_call_output'):
                kind+='/'+event[t['call']]['tool']
            if kind=='message' and t.get('role')=='developer' and any(
                h['sha']==fp0(x) for h in t['parts'] for x in q['request']['views']):
                kind='G index message'
            sizes[kind]+=t['size']
        other=q['forward']['bytes']-sum(sizes.values())
        assert other>0
        sizes['remaining JSON and tool definitions']=other
        assert len(q['request']['views'])==int(doc['arm']=='D')
        assert (sizes['G index message']>0)==(doc['arm']=='D')
        assert sum(sizes.values())==q['forward']['bytes']
        blocks.append(dict(request=j,phase=q['phase'],bytes=q['forward']['bytes'],
            forwarded=bool(q.get('billing_id')),breakdown=dict(sizes)))
    sent=[q for q in rows if 'billing_id' in q]
    def costs(batch):
        tok=Counter()
        for v in batch:
            u=v['usage'];b=u['input_tokens'];c=u['input_tokens_details']['cached_tokens'];o=u['output_tokens'];r=u['output_tokens_details']['reasoning_tokens']
            tok.update(requests=1,wire_bytes=v['forward']['bytes'],input=b,cached=c,uncached=b-c,output=o,reasoning=r,
                tokens=b+o,charge_nanoUSD=750*(b-c)+75*c+4500*o,
                at_uncached_input_prices_nanoUSD=750*b+4500*o)
        return dict(tok)
    by_phase=[]
    for z in doc['action_log']:
        i=z['phase']
        n,=[ix for ix,e in enumerate(sent,1) if e['phase']==i and any(b.get('name')=='submit_revision' for b in e['actions'])]
        by_phase.append(dict(through=i,elapsed_seconds=round((z['when']-doc['task_begin'])/1e9,6),**costs(sent[:n])))
    return dict(chargeable=costs(sent),through_commit=by_phase,object_sizes=blocks)
def fp0(x):
    import hashlib
    return hashlib.sha256(x.encode()).hexdigest()
def run_tests():
    assert sys.version_info[:3]==(3,12,2),'use experiment Python 3.12.2 to match rule signatures'
    result={'kind':'post-hoc copies only','changed_live_scores':False,'model_calls':0,'program_python':'3.12.2',
        'recorded_policy':HIST,'replays':{},'transport':{}}
    for k in 'AD':
        doc=get(run.LIVE/f'run{k}1/{k}.json')
        result['replays'][k]=sensitivity(doc)
        result['transport'][k]=transport_stats(doc)
    stream=result['transport']['D']['object_sizes']
    assert len(stream)==13 and [e['forwarded'] for e in stream]==[True]*12+[False]
    assert stream[-1]['breakdown']['reasoning']==120136 and stream[-1]['breakdown']['G index message']==874
    assert stream[-1]['breakdown']['function_call_output/g_evidence']==25487
    assert stream[-1]['bytes']-190000==174
    return result
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in (['save'],['check'],['preview'])
    os.umask(0o077)
    d=run_tests()
    if sys.argv[1:]==['save']:write(R/'diagnostic.json',d)
    if sys.argv[1:]==['check']:assert get(R/'diagnostic.json')==d
    for k in 'AD':
        print(k,'unchanged, policy removed, with note, wrong count, without actor',[
            sum(q.get('accepted',False) for q in frames) for frames in d['replays'][k].values()])
        print(k,'through fourth',d['transport'][k]['through_commit'][3])
    print('last local only',d['transport']['D']['object_sizes'][-1])

