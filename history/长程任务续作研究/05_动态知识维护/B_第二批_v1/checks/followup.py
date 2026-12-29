"""Post hoc, offline follow-up of two P3 statements. No model prompts are sent."""
from pathlib import Path
import sys,re
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from desk import Desk,LIMIT
from shelf import ReleaseShelf
from collect import load,save,need,sha
check=root/'checks/P3'
def replay(m,t,s):
    d=root/'runs/P3'/m/str(t)
    previous=load(d.parent/'1/final.json') if t==2 else None
    desk=Desk(s,m,previous)
    log=[];rows=[];cost=0;wall=0
    if m=='R':
        first=load(d/'opening.json')
        need(desk.fetch(['topic *'])==first,'opening')
        log.append(first)
    for q in sorted(d.glob('step*/request.json')):
        prompt=load(q)['messages'][0]['content']
        ref,fold=desk.prompt(log,cost,wall)
        need(prompt==ref,q)
        if t==2:
            need(previous['handoff'] in ref and previous['notes'] in ref,'missing prior')
        visible={i for o in log[fold:] for i in o['shown']}
        queued={i for o in log[fold:] for i in o['queued']}-visible
        seen={(f,n) for i in visible for f,n in desk.pages[i-1][1]}
        selected=[]
        for f,n in sorted(seen):
            if (f.endswith('/tests/test_datetime.py') and 631<=n<=636 or
                f=='2.5.3/PKG-INFO' and n==40 or f=='2.5.3/pyproject.toml' and n==69 or
                f.endswith('/HISTORY.md') and f.startswith('2.') and re.search(
                    r'(?m)^'+re.escape(f)+':'+str(n)+r' .*?(?:2\.14\.[56]|## v2\.5\.3|timezone assumption fix|infer timezone)',prompt)):
                selected.append(f+':'+str(n))
        rows.append(dict(step=q.parent.name,chars=len(ref),folded=fold,shown=sorted(visible),
                         waiting=sorted(queued),selected_source_locations=selected))
        bill=load(q.with_name('usage.json'))
        cost+=bill['input']+bill['output']
        wall=round(wall+bill['wall'],4)
        if q.with_name('observation.json').exists():
            ob=load(q.with_name('observation.json'))
            need(desk.fetch(ob['ops'])==ob,q)
            log.append(ob)
    result=load(d/'final.json')
    found={}
    for k in ('handoff','notes'):
        need(result[k].strip()==(d/(k+'.md')).read_text().strip(),k)
        found[k]=[i for i,x in enumerate(result[k].splitlines(),1) if re.search(
              r'2\.5\.3|2\.14\.[56]' if m=='L' else r'零点|时区|2\.6\.2|UTC',x)]
    data=dict(requests=rows,old_chars={k:len(previous[k]) if previous else 0 for k in ('handoff','notes')},
              lines_for_human_review=found)
    if t==1:
        if m=='R':
            key='2.6.0/tests/test_datetime.py'
            need([key,631] in log[-1]['seen'] and not any([key,636] in a for _,a in desk.pages),key)
            cmd='read '+key+':631-636'
            expect=[key,636]
        else:
            expect=['2.5.3/pyproject.toml',69]
            need('grep 2.5.3/pyproject.toml pydantic-core|requires-python' in log[-1]['ops']
                 and 31 in rows[-1]['waiting'] and expect in desk.pages[30][1]
                 and not any(expect in o['seen'] for o in log),expect)
            cmd='more 31'
        alternative=desk.fetch([cmd])
        need(expect in alternative['seen'],cmd)
        data['offline_access_only']=dict(ops=cmd,chars=len(alternative['text']),
            fits_beside_last_prompt=len(ref)+len(alternative['text'])<=LIMIT,
            text=alternative['text'])
    return data
def main():
    need((root/'qc/P3-2.technical.json').is_file(),'technical first')
    lock=sha((check/'次期前核查约定.md').read_bytes())
    need(lock=='8a2983ea80e6c3d6af33da299c515903eddfaf6b80b5a8edebfbe8d9ea2a1500','追查约定变化')
    rec=dict(rule_sha256=lock,scope='只查已选两条，定位候选行另由人工读上下文。反事实只验证工具可读和字符空间。')
    for t in [1,2]:
        s=ReleaseShelf('P3',t)
        for m in 'RL':
            x=rec[m+str(t)]=replay(m,t,s)
            print(m,t,x['old_chars'],x['lines_for_human_review'],x['requests'][-1]['selected_source_locations'])
    save(check/'followup.json',rec)
if __name__=='__main__':main()
