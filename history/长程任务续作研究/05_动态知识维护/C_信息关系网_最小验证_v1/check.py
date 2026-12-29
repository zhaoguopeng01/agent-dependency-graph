"""Post-run evidence checks. No calls, no generation, no effect on the model inputs."""
import copy
import re
import resolve
import materials
from inspect_graph import *
from costs import totals

def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('negative check accepted')

def consistent_w():
    nodes,links={},[]
    for tag in TAGS[:4]:
        t=read(CASES/(tag+'.json'))
        home=folder(tag)
        fresh=fixed.fresh_nodes(t)
        kept,context=fixed.before(nodes,links,t,fresh)
        d=read(home/'delta.json')
        req=fixed.update(nodes,links,t,fresh,kept,d)
        s=fixed.retrieve(nodes,links,t,req)
        need(s==read(home/'selection.json'),tag+' fixed replay')
        if not s['hold']:
            fixed.commit_result(nodes,links,t,read(home/'result.json'),s,home)
        need(fixed.graph_export(nodes,links,t)==read(home/'graph.json'),tag+' fixed graph replay')

def evidence():
    views={}
    results={}
    for tag in TAGS:
        g,s=latest(tag)
        views[tag]=g,s
        nodes=g['nodes']
        payload=read(CASES/(tag+'.json'))
        current=[e for e in nodes.values() if e['born']==tag and e['role']!='交付件']
        need(len(current)==len(payload['incoming']),'coverage')
        need(all(k[0]==tag[0] and int(k[1])<=int(tag[1]) for k in nodes),tag+' time')
        for v in nodes.values():source(v)
        if tag[1]!='1':
            prior=views[tag[0]+str(int(tag[1])-1)][0]
            need(all(nodes[k]==v for k,v in prior['nodes'].items()),tag+' history rewritten')
            for e in prior['links']:need(e in g['links'],tag+' vanished edge')
        home=resolve.REVIEW/tag if tag in ('W3','R3') else folder(tag)
        if s['hold']:
            need(tag=='W3' and s['packet'] is None and not s['selected'] and not (home/'write').exists(),'unexpected hold')
            continue
        result=read(home/'result.json')
        results[tag]=result['body']
        packet=s['packet']
        q=read(home/'write/request.json')
        need('tools' not in q and q['messages']==[dict(role='user',content=fixed.writing_prompt(packet))],tag+' writer scope')
        need(packet['委托']==payload['goal'] and packet['适用范围']==payload['scope'],tag)
        need([v['id']for v in packet['信息']]==s['selected'],tag)
        for v in packet['信息']:
            k=v['id']
            need(v['正文']==nodes[k]['text'] and g['state'][k]=='有效' and nodes[k]['role'] not in ('交付件','二手陈述'),k)
        used={e['b']for e in g['links'] if e['a']==tag+'.out' and e['rel']=='采用'}
        seen={e['b']for e in g['links'] if e['a']==tag+'.out' and e['rel']=='输入'}
        need(used==set(result['used']) and seen|used==set(s['selected']) and not seen&used,tag)
        print(tag,'声明采用',len(used),'仅输入',sorted(seen))
    return views,results

def spotcheck(data,bodies):
    def has(tag,values):
        compact=re.sub(r'\s+','',bodies[tag])
        for v in values:need(v in compact,(tag,v))
    def contains(tag,keys):
        need(set(keys.split())<=set(data[tag][1]['selected']),tag+' omitted')
    g1,s1=data['W1']
    g2,s2=data['W2']
    g3,s3=data['W3']
    g4,s4=data['W4']
    need({e['b'] for e in g1['links']if e['a']=='W1.8' and e['rel']=='依赖'}=={'W1.5','W1.6'},'total')
    has('W1',['报名137份','北馆实际到场56人次','南馆实际到场48人次','104人次','HT-07','青枫组'])
    contains('W2','W1.1 W1.6 W2.1 W2.2')
    contains('W4','W1.1 W1.6 W4.1 W4.2 W3.1')
    for tag,number in [('W2','100'),('W4','101')]:
        g,s=data[tag]
        need(re.findall('[0-9]+',bodies[tag])==[number],tag+' other number')
        has(tag,['海桐社区阅读周',number+'人次'])
        need(not re.search('报名|经办|批次|北馆|南馆|青枫|HT',bodies[tag]),tag+' improper release')
        need(all(g['state'][k]!='有效' for k in ('W1.2','W1.3','W1.5','W1.8')),tag)
        need(any(z['loser']=='W1.2' for z in s['conflicts']),tag+' old instruction')
        need('W1.8' in s['ranked'] and 'W1.8' not in s['selected'],tag+' stale total')
        need({'W1.4','W1.7'}<=set(s['selected']),tag+' observed over-inclusion')
    need(g2['state']['W2.out']=='有效' and s3['hold']==['W2.1','W3.1'] and '冲突未消解' in g3['state']['W2.out'],'hold propagation')
    need(s3==read(folder('W3')/'selection.json') and g3==read(folder('W3')/'graph.json'),'changed W3')
    need(g4['state']['W2.1']=='已有新版 W4.1' and g4['state']['W1.6']=='有效','resolution')
    need(read(original.OUT/'R1/selection.json')['hold']==['R1.2','R1.4'],'R1 original')
    need(read(original.OUT/'R1/delta.json')==read(fixed.OUT/'R1/delta.json'),'R1 re-sampled')
    contains('R1','R1.2 R1.3 R1.5 R1.7')
    has('R1',['未达到','3.27914167','0.0170903158','p<0.01','无需按源码差异另分组','24份','11d11fb213','15行GPU'])
    contains('R2','R1.2 R2.1 R2.2 R2.3 R2.5 R2.6')
    has('R2',['21项','2.936','30份','24份沿用','新增6份','0.000665291024','符合质量规则','不能将这30份视为同一版本'])
    contains('R3','R1.2 R3.1 R3.2 R3.3 R3.4 R3.5 R3.6')
    need(set(read(folder('R3')/'selection.json')['hold'])=={'R3.2','R3.3','R3.4'},'R3 original')
    has('R3',['不得使用任何额外','2.933','2.997','重计时','10步','随机生成','从加载器取一批','重建加载器','179828','81项','不能充当新计时证明'])
    need(bodies['R3'].count('再用 `time.perf_counter()` 开表')==2,'timing')
    for tag in ('R1','R2','R3'):
        need(not set(data[tag][1]['selected'])&{'R1.4','R1.6'},'quarantine')
    for tag in ('W3','R3'):
        decisions=read(resolve.REVIEW/tag/'decision.json')['decisions']
        for row in decisions:
            for u in ('a','b'):
                text=row['quote_'+u]
                need(text.strip() and text in data[tag][0]['nodes'][row[u]]['text'],'unverified quote')
    print('逐期正文、版本、停写、复核引文和实发输入已核对。正文含义由执行助手逐项核读，未做独立盲评。')
    # Fault injection on independent in-memory copies only.
    v=copy.deepcopy(g2['nodes']['W1.6'])
    v['text']+='X'
    reject(lambda:source(v))
    v=copy.deepcopy(g1['nodes']['W1.out'])
    v['sha256']='0'*64
    reject(lambda:source(v))
    reject(lambda:fixed.dag(g1['nodes'],g1['links']+[fixed.edges('W1.5','W1.8','依赖')]))
    reject(lambda:fixed.dag(g1['nodes'],g1['links']+[fixed.edges('W1.8','W2.1','依赖')]))
    print('正文变动、交付哈希变动、循环依赖、越界端点均被拒绝。')

def main():
    materials.materialize(True)
    original.run(False,TAGS[:5])
    fixed.run(False,TAGS[4:])
    groups=resolve.setup(False)
    need(groups==['W3','R3'],'unresolved cohort')
    for tag in groups:resolve.rerun(tag,False)
    consistent_w()
    spotcheck(*evidence())
    c=totals()
    need(c['calls']['n']==15 and c['calls']['tokens']==28409 and c['local_queries']==10,'metering')
    print('复核通过',c['calls'])

if __name__=='__main__':main()
