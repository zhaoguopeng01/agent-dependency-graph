"""Reconstruct v3 controls from immutable records. No calls, no scoring feedback."""
from pathlib import Path
import sys,json,hashlib,ast,re
HERE=Path(__file__).resolve().parent
PRE=HERE.parent/'G5_1_v1'
sys.path.insert(0,str(PRE))
import g51
V3=HERE.parent/'G5_1_Codex真实采纳_v3'
V2=HERE.parent/'G5_1_Codex源码接入_v2'
from text51 import memo
def get(p):return json.loads(p.read_bytes())
def grades():
    const={}
    for x in ast.parse((V3/'grade.py').read_text()).body:
        if isinstance(x,ast.Assign):
            if x.targets[0].id=='_RUBRIC':
                return {k.value:[const[i.id] for i in vs.elts] for k,vs in zip(x.value.keys,x.value.values)}
            const[x.targets[0].id]=ast.literal_eval(x.value)
def old():
    prior=g51.G51()
    prior.file('schedule','id\t开始\n7\t10:00')
    prior.publish_table('s',1,'schedule',key='id',fields=['开始'],complete=True)
    prior.record_edit('report',dict(file='report',mode='set',text='仅限线下参会者，改期后不再生效。'),scope='s',decoder=memo)
    silent=not prior.object_pending('report') and not prior.unmapped
    a=grades();rows=[]
    for name in ['run1_d','run2_d','repeat_d']:
        r=get(V3/'records'/(name+'.json')); track=r['track']
        for v,z in zip(r['requests'],r['actions']):
            if z['tool']!='submit_revision':continue
            i=v['phase'];acts,count,need=a[track][i-1]
            got=set(re.findall(r'([\w.-]+)@',v['views'][0]));candidate=z['args']
            rows.append(dict(case=name,period=i,need=list(need),delivered=bool(v['views']),missing=sorted(set(need)-got),
                             cited=set(need)<=set(candidate['refs']),business=list(acts)==candidate['action'] and count==candidate['songCount']))
    main=rows[:9]
    reads={str(k):sum(len(f['opened']) for name in ['run1_d','run2_d'] for f in get(V3/'records'/(name+'.json'))['feed'] if f['cache']==k) for k in [True,False]}
    native={a:get(V2/'records'/('p2_memory_'+a+'.json'))['native_read'] for a in 'AD'}
    assert native=={'A':True,'D':False} and silent and reads=={'True':72,'False':72}
    assert [sum(r[k] for r in main) for k in ['delivered','cited','business']]==[9,9,7]
    assert [r['period'] for r in main if r['missing']]==[3,5]
    for arm in ('a','d'):
        for label in ('run1','run2'):
            v=get(V3/'records'/(label+'_'+arm+'.json'))['requests'][0]
            assert set(v['tools'])=={'read_public','submit_revision'}
    return dict(silent_empty=silent,old_model_tools=v['tools'],v2_explicit_read=native,read_by_cache_hit=reads,coverage=rows)
if __name__=='__main__':print(json.dumps(old(),ensure_ascii=False,indent=1))
