"""Reconcile the independent selectors without treating repeated sources as new projects."""
from diagnostics import *
import statistics as st
from pathlib import Path

def table(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return {(r['key'],r['arm']):r for r in csv.DictReader(stream)}
def main():
    verify()
    oldpath=DIR/'gpt_agent';newpath=DIR/'isolated_gpt'
    old=table(oldpath/'predictions.csv');new=table(newpath/'predictions.csv')
    local={(r['key'],r['arm']):r for r in extract_table() if r['rep']==0}
    g=read(OUT/'gold.json')
    comparisons=[];perf=[]; misses=defaultdict(list)
    assert len(old)==len(new)==144
    for key in sorted(g):
        u=g[key];l=oldpath/'run'/key;r=newpath/'run'/key
        left=read(l/'index.json')['mapping'];right=read(r/'index.json')['mapping']
        for arm in ['selector','A5','E5','F12']:
            x=l/'selector' if arm=='selector' else l/'calls'/left[arm]
            y=r/'selector' if arm=='selector' else r/'calls'/right[arm]
            oq=read(x/'request.json');nq=read(y/'request.json')
            oraw=read(x/'result.json');nraw=read(y/'result.json')
            assert oq['model']==nq['model'] and oq['reasoning']==nq['reasoning_effort']=='medium'
            assert oq['schema']==nq['response_format']['json_schema']['schema']
            equal=oq['prompt']==nq['messages'][0]['content']
            if arm in ('selector','F12'):assert equal
            if arm in ('A5','E5'):
                assert equal==(set(old[key,arm]['read_docs'].split())==set(new[key,arm]['read_docs'].split()))
            perf.append(dict(project=u['project'],case=key,arm=arm,equal=int(equal),
                C2_input=oraw['usage'][0]['input_tokens'],C3_input=nraw['usage']['prompt_tokens'],
                C2_output=oraw['usage'][0]['output_tokens'],C3_output=nraw['usage']['completion_tokens']))
        d=dict(project=u['project'],case=key,family=u['kind'],stage=u['stage'])
        for label,rows in [('S1',local),('C2',old),('C3',new)]:
            for a in ('A5','E5','F12'): d[label+'_'+a]=int(rows[key,a]['passed'])
            r=rows[key,'A5'];d[label+'_A5_found']=int(r['found'])
            if u['stage'] and not int(r['found']) and not int(r['passed']):misses[label].append(u['project'])
        comparisons.append(d)
    comparisons.sort(key=lambda r:(r['project'],r['stage']))
    rows_csv(SUP/'interfaces_match.csv',perf);rows_csv(SUP/'interfaces_outcomes.csv',comparisons)
    res={};res['changed_missed_failed']={k:sorted(misses[k]) for k in ('S1','C2','C3')}
    res['all_three_miss']=sorted(set(misses['S1']) & set(misses['C2']) & set(misses['C3']))
    res['cost_matched']={}
    for arm in ('selector','F12','A5','E5'):
        subset=[t for t in perf if t['arm']==arm and t['equal']]
        res['cost_matched'][arm]=dict(n=len(subset),
            median_input_C2=st.median(x['C2_input'] for x in subset) if subset else None,
            median_input_C3=st.median(x['C3_input'] for x in subset) if subset else None,
            median_input_decrease=st.median(x['C2_input']-x['C3_input'] for x in subset) if subset else None)
    res['per_checkpoint']={}
    for label in ['S1','C2','C3']:
        hold=[r for r in comparisons if r['stage']==0];change=[r for r in comparisons if r['stage']==1]
        a=label+'_A5';e=label+'_E5';f=label+'_F12'
        res['per_checkpoint'][label]=dict(missed=sum(1-r[a+'_found'] for r in change),
          delivered_wrong_having_read=sum(r[a+'_found']*(1-r[a]) for r in change),
          repaired=sum(r[e]*(1-r[a]) for r in change),new_wrong_on_hold=sum(r[a]*(1-r[e]) for r in hold),
          full_errors=sum(1-r[f] for r in comparisons))
    write(SUP/'interfaces.json',res);print(res)
if __name__=='__main__':main()
