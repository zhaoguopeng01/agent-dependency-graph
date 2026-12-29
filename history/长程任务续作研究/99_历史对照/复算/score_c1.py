"""Recompute C1 from archived replies in a temporary scoring directory. No inference."""
import csv,json
from analysis import DIR,hashfile,read,same,verify,write

ALT=DIR/'codex_review'

def cohort():
    path=ALT/'cohort.json'
    assert hashfile(path)=='7a287ec7e7c315ec8025602e1690de295e8e1b127f38d433d732ffa731204835'
    rows=read(path)['cases']
    assert len(rows)==42
    assert all(hashfile(DIR/r['prompt_file'])==r['sha'] for r in rows)
    return rows

def grade():
    verify()
    g=read(DIR/'evaluation'/'gold.json');rows=[]
    for r in cohort():
        path=ALT/('obs%02d'%r['seq'])
        x=read(path/'result.json');q=read(path/'request.json')
        local=read(DIR/r['prompt_file'])
        assert q['prompt']==local['messages'][0]['content'] and q['schema']==local['format']
        assert not x['tools_observed'] and x['auth']=='ChatGPT' and len(x['usage'])==1
        try:v=json.loads(x['answer'])
        except (ValueError,TypeError):v={}
        if not isinstance(v,dict):v={}
        for k in ('report','queue'):
            if k in v:assert read(path/(k+'.json'))==v[k]
        good=same(v,g[r['key']]['expected'])
        rows.append({k:r[k] for k in ('seq','project','key','arm','stage','family','passed')}|
                    dict(cli_pass=int(good),input_tokens=x['usage'][0]['input_tokens'],out_tokens=x['usage'][0]['output_tokens'],
                    cached_input=x['usage'][0].get('cached_input_tokens',0),seconds=x['elapsed'],raw=x['answer']))
    a=ALT/'scored.csv'
    with a.open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    def summary(a):
        return {'n':len(a),'local':sum(r['passed'] for r in a),'cli':sum(r['cli_pass'] for r in a)}
    result=dict(calls=len(rows),input=sum(r['input_tokens'] for r in rows),cache=sum(r['cached_input'] for r in rows),
                output=sum(r['out_tokens'] for r in rows),time_s=sum(r['seconds'] for r in rows))
    for flag in (0,1):
        result['F12_local_pass_'+str(flag)]=summary([r for r in rows if r['arm']=='F12' and r['passed']==flag])
        for arm in ('A5','E5'):
            result[arm+'_stage_'+str(flag)]=summary([r for r in rows if r['arm']==arm and r['stage']==flag])
    write(ALT/'summary.json',result);print(result)

if __name__=='__main__':
    grade()
