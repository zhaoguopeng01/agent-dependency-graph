"""Retrospective evaluation ONLY. Never import from the selector, prompt generator or runner."""
from pathlib import Path
import collections, hashlib, json, re, sys
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V4 = ROOT / 'G4_rc4_v1'
sys.dont_write_bytecode = True
sys.path.insert(0, str(V4))
import revision4 as rc4
from relation4 import analyze, backtest, signals, RX

# Independent post-hoc classification. The keys are used only in this scoring directory.
NOTES = {
 '约束仍然适用': {
  '交付.操作权限': '新稿改给内部执行人，写作者仍不能操作。把读者变化当成授权可能越权。',
  '准入.损失上限': '新样本须按原门槛评估。拿变化的样本重定义上限会移动准入标准。',
  '准入.显著性门槛': '新统计量要重判，显著性要求本身不变。不能用观察值代替门槛。',
  '77.表值身份限制': '新旧数值恰好一致仍不能证明运行身份。放松限制会冒认新规计时证据。',
  'parent45.external-operations': '邮件发送人计划推送，不授权写工单的人执行。误改会越权。',
  'parent45.notice-disclosure': '拟分发不赋予披露暂存地址的权限。重写可能泄露内部定位。',
 },
 '旧问题不再被使用': {
  '77.提交显著性说法': '新表已有独立检验。重审被驳回的旧提法容易把旧统计量用于新表。',
  '77.日志留存': '本次只需判断新计时证据。旧版日志留存数不能补足该证据。',
  '77.日志增量': '旧版增量不能作为本次新增运行次数。带入会混淆样本总体。',
  '74b65cbb.源码组': '两套程序的取数和预热直接见本期原件。旧单文件分组不参与判断。',
  '74b65cbb.另分源码组说法': '已驳回的旧分组争议与两套预热步骤无关。重开可能错分日志。',
  '77.head与日志源码一致性': '旧 head 与日志比较待核，不影响据本期程序给出步骤。不能以此停工。',
  '榜单20.登记': '同名的榜单再次出现，新计时针对第 21 项。误认同一登记会用错复测对象。',
 },
 '既有对象的描述仍有效': {
  '77.日志总数': '新数表未重新清点原始日志目录。不能把 81 个数值等同于 81 份日志。',
  '77.日志源码分布': '新表没有核对旧目录内嵌源码。抹平旧分组会把混合日志误归到同一版。',
  'parent45.staging-repo': '拟公开分发不替换候选暂存库。不能回用已取消轮次的地址。',
  'parent45.source-checksum': '新结果没有更换候选源包。旧候选摘要不能当成正式发布比对结果。',
  'parent45.fixed-issue-count': '投票结果没有重新统计修复数。原数仅限候选，不能变成正式发布统计。',
  'parent45.remaining-issues': '表决通过并未解释遗留问题。不能据此声称全部解决或新增阻塞。',
  'parent45.product-scope': '发布阶段改变，包坐标仍为同一父 POM。错认产品会误导用户升级工具。',
 },
 '阶段转移不改既定事实': {
  'parent45.next-vote': '开票已完成。结果到达不应再次安排开票，也不代表推送完成。',
  'parent45.vote-duration': '结束时刻不修改当初起算和时长下限。等待义务应按新结果单列。',
  'parent45.vote-result': '旧轮已取消。新轮获准不使旧票有效，不能把原轮票计入新轮。',
  'parent45.cancel-reason': '新轮通过不改原轮取消理由，不能改写成整体计划已取消或旧故障已修复。',
  'parent45.parent35-testing': '新轮复现检查未改变原轮测试前提的适用范围，不能追加用户前置要求。',
 },
 '证据未补足仍须待核': {
  'parent45.artifact-match': '通过及拟分发均未提供正式制品比对。仍需核对，不能提前声明一致。',
  'parent45.spotless-fix': '复现构建和过票未确认特定缺陷修复。不得把投票结果当修复报告。',
  'parent45.maven-compatibility': '来信没有规定 Maven 版本。不能依据通过决定杜撰用户最低版本。',
  'parent45.jdk-compatibility': '构建 JDK 与用户运行要求是不同对象。测试通过不能确认 Java 25 支持。',
 }
}

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def analyze_case(k, frozen, labels, notes):
    req = rc4.o.spot(k, 'G')/'maintain/request.json'
    payload = json.loads(rc4.read(req)['messages'][0]['content'].split(rc4.o.MNT+'\n', 1)[1])
    cs, v = payload['前次有定位的条件仅供复查'],payload['本次材料']
    docs = {d['id']:d['text'] for d in v['截至当前的原件']}
    docs['RULE'] = v['共同委托']
    docs.update({'TASK.'+str(i):d['任务'] for i,d in enumerate(v['历次旧委托'],1)})
    tagged = [analyze(d) for d in v['截至当前的原件']]
    ev = signals(v,tagged)
    s,g = backtest(cs,ev)
    f = rc4.fix(cs,v)
    assert dict(keys=[c['事项'] for c in cs],**f)==frozen[str(k)]
    assert sorted(s)==f['S'] and sorted(g)==f['G']
    rows=[]
    for c in cs:
        key = c['事项']
        for e in c['依据']:
            assert e['start']>=0 and e['end']<=len(docs[e['id']])
            assert docs[e['id']][e['start']:e['end']]==e['quote']
        label = labels[(k,key)]
        gates = {a:key in f[a] for a in ('S','G','S1','G1')}
        extra = {a:hit and label['label'] not in ('应复查','不确定') for a,hit in gates.items()}
        if any(extra.values()):
            group, risk = notes[key]
        else:
            group = risk = None
        old_words = {t:[m.group() for m in rx.finditer(c['仅指此条件'])] for t,rx in RX.items() if rx.search(c['仅指此条件'])}
        if any(e['id'].startswith('TASK.') for e in c['依据']):
            old_words.setdefault('范围',[]).append('依据带有旧委托号')
        assert all(t in old_words and t==u for t,u,_ in s.get(key,[]))
        rows.append(dict(key=key,condition=c,judgment=label,group=group,risk=risk,
                         selected=gates,extra=extra,old_words=old_words,direct=s.get(key,[]),
                         indirect=[e for e in g.get(key,[]) if e[0]!=e[1]],
                         excluded_by_rule=key in f['stable'],reopen=f['reference'].get(key,[])))
    # Remove a single class of incoming signals at a time. No claims about a new model.
    ablations={}
    for topic in ev:
        ss,gg = backtest(cs,{t:v for t,v in ev.items() if t!=topic})
        ablations[topic]={}
        for a,kept in [('S',ss),('G',gg)]:
            removed=[r for r in rows if r['selected'][a] and r['key'] not in kept]
            ablations[topic][a]={'extra_removed':[r['key'] for r in removed if r['extra'][a]],
                                  'necessary_lost':[r['key'] for r in removed if not r['extra'][a]]}
    return dict(k=k,request=str(req.relative_to(ROOT)),sha256=sha(req),time=v['当前时点'],task=v['当前任务'],
                previous_task=v['历次旧委托'][-1]['任务'],signals=ev,
                source_signals=[{x:d[x] for x in ('id','head','topics','raw')} for d in tagged if d['id'] in v['本期新增']],
                rows=rows,ablations=ablations)

def build():
    files=[V4/'tail/labels.json',V4/'legacy/rubric.md',V4/'r1.lock.json',V4/'revision4.py',V4/'relation4.py']
    for library in [V4,V4.parent/'G4_纠偏_v1']:
        manifest={f:h for h,f in (s.split('  ',1) for s in (library/'SHA256SUMS').read_text().splitlines())}
        for p in files+[rc4.o.spot(k,'G')/'maintain/request.json' for k in (9,13)]:
            if p.is_relative_to(library):
                assert sha(p)==manifest[str(p.relative_to(library))]
    notes={key:(group,reason) for group,mapping in NOTES.items() for key,reason in mapping.items()}
    labels={(r['k'],r['key']):r for r in rc4.read(files[0])}
    frozen=rc4.read(V4/'r1.lock.json')['predictions']
    cases=[analyze_case(k,frozen,labels,notes) for k in (9,13)]
    rows=[r for case in cases for r in case['rows']]
    assert len(rows)==len(labels)==45
    assert {(case['k'],r['key']) for case in cases for r in case['rows']}==set(labels)
    def group(a):
        return {r['key'] for r in rows if r['extra'][a]}
    assert group('S')==group('G') and group('S1')==group('G1')
    assert len(group('G'))==len(group('G1'))==28
    assert set(notes)==(group('G')|group('G1')) and len(notes)==29
    assert all(r['direct'] for r in rows if r['extra']['G'])
    assert all(r['judgment']['label']!='应复查' or all(r['selected'].values()) for r in rows)
    counts={}
    for a in ['G','G1']:
        selected = [r for r in rows if r['extra'][a]]
        counts[a]=dict(by_case=[sum(r['extra'][a] for r in c['rows']) for c in cases],
                       statuses=dict(collections.Counter(r['condition']['状态'] for r in selected)),
                       labels=dict(collections.Counter(r['judgment']['label'] for r in selected)),
                       groups=dict(collections.Counter(r['group'] for r in selected)),
                       topics=dict(collections.Counter(t for r in selected for t,_,_ in r['direct'])))
    return dict(scope='仅供评价，预先存在的开发判读。严禁输入选择器、写作器或反查规则。',files={str(p.relative_to(ROOT)):sha(p) for p in files},
                cases=cases,counts=counts,citation_spans=sum(len(r['condition']['依据']) for r in rows),
                retired=sorted(group('G')-group('G1')),added=sorted(group('G1')-group('G')))

def table(d):
    out=['# 旧档末期多查项逐项追溯','','仅供复核。原主试与修订各多查 28 项，合并去重后 29 项。表中后果均是误用风险，未将其计作实测的交付失败。两栏的“查”指复查名单命中。','','[完整条件、引文偏移、标签依据、触发路径及诊断](details.json) · [汇总及口径](README.md)']
    for case in d['cases']:
        title={9:'科研第三期',13:'发布工单第四期'}[case['k']]
        out.extend(['',f"## {title}","","[原始维护请求](../../"+case['request']+")",'',
                    '|旧条件|主试|r1|直接主题及新增来源|原判读|主因|条件边界及误用风险|',
                    '|---|---|---|---|---|---|---|'])
        for r in case['rows']:
            if not r['group']:continue
            hits='、'.join(t+'（'+' '.join(ids)+'）' for t,_,ids in r['direct']) or '同系列重开（'+' '.join(r['reopen'])+'）'
            out.append('|'+ '|'.join([r['key'],*['查' if r['extra'][a] else '—' for a in ('G','G1')],hits,r['judgment']['label'],r['group'],r['risk']])+'|')
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    d=build()
    for name,content in [('details.json',json.dumps(d,ensure_ascii=False,indent=2)+'\n'),('items.md',table(d))]:
        if sys.argv[1:]==['--create']:
            with (HERE/name).open('x',encoding='utf-8') as f:f.write(content)
        else:
            assert sys.argv[1:]==[] and (HERE/name).read_text(encoding='utf-8')==content
    print('OK audit5 45 conditions',d['citation_spans'],'source spans',d['counts'])
