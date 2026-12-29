"""Offline subscriptions, not an intervention in the locked run."""
from run4 import *
def intent(text):
    probes={'结束':'结束|到期|取消|终止|撤回|作废','重新采用':'重新|再次|重启|恢复|再按|仍按|沿用','待核':'待定|另行通知|尚未|未确认','暂停':'暂缓|暂停|停止'}
    return [[key,a,b,x] for a,b,x in units(text) for key,pat in probes.items() if re.search(pat,x)]
def fix(cs,v):
    rows=[analyze(d) for d in v['截至当前的原件']]
    old={r['id']:r for r in rows if r['id'] not in v['本期新增']}
    new=[r for r in rows if r['id'] in v['本期新增'] and not r['low']]
    ev=signals(v,rows)
    simple,linked=backtest(cs,ev)
    def family(r):return r['family'].strip().lower()
    def is_rule(r):return bool(re.search('通用规范|手册|制度|规范性|条款|准则',r['head']))
    def first(r):
        h=r['head'].split(' | ')[-1]
        return re.match(r'(?i)^(re:|fwd?:|回复|转发|\[(result|cancel))',h.strip()) is None
    net=Network('current_scope','AB')
    net.begin('subscriptions',1)
    keys={};norms=set()
    for r in old.values():
        net.put(('source',r['id']),r['head'],[r['id']])
    for c in cs:
        key=c['事项'];dest=('condition',key);sources=set(e['id'] for e in c['依据'])
        keys[key]=sources
        net.put(dest,c,sources,status='pending',scope='定位')
        for i in sources.intersection(old):
            family_key=('series',family(old[i]))
            net.link(family_key,dest)
            net.link(('source',i),dest)
        if all(i=='RULE' or i in old and is_rule(old[i]) for i in sources):norms.add(key)
    net.commit()
    net.begin('delta',2);restore=set();matches=defaultdict(set)
    for r in new:
        if first(r) and family(r):
            z=('series',family(r));net.put(z,r['head'],[r['id']])
            for c in net.children(z):matches[c[1]].add(r['id'])
    policy=any(is_rule(r) for r in new) or bool(re.search('修正|变更|废止|覆盖|推翻|替代|取消规定|更正|修订条款',v['当前任务']))
    stable=norms-set(matches) if not policy else set()
    restore={c['事项'] for c in cs if c['状态']=='仅历史' and c['事项'] in matches}
    cue=intent(v['当前任务'])
    assert all(v['当前任务'][a:b]==x for _,a,b,x in cue)
    for name in restore:
        net.put(('reopen',name),sorted(matches[name]),matches[name],status='pending',scope='历史条件，仅供比较，不授权')
    net.commit()
    assert net.links_at(2)==dict(net.links)
    result=dict(S=sorted(simple),G=sorted(linked),S1=sorted(set(simple)-stable|restore),G1=sorted(set(linked)-stable|restore),
        stable=sorted(stable),reopen=sorted(restore),reference={k:sorted(matches[k]) for k in sorted(restore)},cue=cue)
    assert result['S1']==sorted({k for k in simple if k not in stable}.union(restore))
    return result
def predict():
    out={}
    for k in [2,3,8,11,12,9,13]:
        s=read(o.spot(k,'G')/'maintain/request.json')['messages'][0]['content']
        d=json.loads(s.split(o.MNT+'\n',1)[1]);cs=d['前次有定位的条件仅供复查']
        out[str(k)]=dict(keys=[x['事项'] for x in cs],**fix(cs,d['本次材料']))
    return out
def frozen():
    return dict(parent=digest(LOCK),development=digest(P/'migration.json'),rubric=digest(P/'legacy/rubric.md'),code=digest(P/'revision4.py'),plan=digest(P/'r1plan.md'),predictions=predict())
if __name__=='__main__':
    put(P/'r1.lock.json',frozen());print(digest(P/'r1.lock.json'))
