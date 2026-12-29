"""Independent input packaging test. For every update a separate offline subprocess gets only previous structured values and the current release(s).
No model invocation. Only the harness compares the constructed predictions to the frozen run.
"""
import json,sys,subprocess,hashlib
from pathlib import Path
import sol_state_replay as replay
def encoded(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def digest(x):return hashlib.sha256(encoded(x)).hexdigest()
def inner():
    packet=json.loads(sys.stdin.buffer.read())
    assert set(packet)=={'state','incoming','kind'}
    if packet['kind']=='conference':
        assert len(packet['incoming'])==1
        v=replay.conference(packet['state'],packet['incoming'],True)
    else:
        assert packet['kind'] in ['npm','pypi']
        v=replay.software(packet['state'],packet['incoming'],packet['kind']=='npm')
    sys.stdout.buffer.write(encoded(v))
def outer():
    old=replay.load(replay.F/'state-only-predictions.json')
    assert old['program']==replay.h(Path(replay.__file__))
    expected={(r['code'],r['i']):r for r in old['results'] if r['code'][0]=='S' or r['mode']=='latest'}
    all_rows=[]
    for c in sorted({k[0] for k in expected}):
        v=replay.load(replay.BASE/f'cases/{c}.json')
        initial={name:text for name,text in v['initial'].items() if name.endswith(('.csv','.json','.txt'))}
        d='conference' if c[0]=='T' else v['key'].split('/')[0]
        state=replay.roster(initial) if d=='conference' else replay.config(initial,v['name'],d=='npm')
        assert len(state)==(9 if d=='conference' else 3)
        for i,items in enumerate(v['intake'][1:],1):
            if d=='conference':
                last=max(items,key=lambda key:int(key.split('/')[1].split('_')[0]))
                items={last:items[last]}
            packet=dict(state=state,incoming=items,kind=d)
            prediction,carried=json.loads(subprocess.check_output([sys.executable,'-B',str(Path(__file__).resolve()),'single'],input=encoded(packet)))
            r=expected[c,i]
            assert state==r['prior'] and prediction==r['current'] and carried==r['retained']
            all_rows.append(dict(code=c,i=i,old_n=len(state),kept=len(carried),new_files=sorted(items),input_bytes=len(encoded(packet)),input_sha=digest(packet),output_sha=digest(prediction)))
            state=prediction
    assert len(all_rows)==36 and sum(x['old_n'] for x in all_rows)==216
    rec=dict(checker=replay.h(Path(__file__)),predictions=replay.h(replay.F/'state-only-predictions.json'),passed=len(all_rows),records=all_rows)
    replay.save(replay.F/'state-only-limited-input.json',rec)
    print('same state in',len(all_rows),'separate updates',sum(len(x['new_files']) for x in all_rows),'new docs',sum(x['kept'] for x in all_rows),'carried field sets')
if __name__=='__main__':
    (inner if sys.argv[-1]=='single' else outer)()
