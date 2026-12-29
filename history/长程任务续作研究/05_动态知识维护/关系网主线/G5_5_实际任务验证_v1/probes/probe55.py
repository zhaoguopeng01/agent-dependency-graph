"""G5.5 独立离线边界探针。每次调用创建新目录。只用合成输入和手工协议回包。"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp
import json
import sys
import traceback

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
PINS = {
    'G5_4_v1/g54.py': '475bb398b61805044e2758b695c05f062375b12ccaa7e9434b8775ebb1d58547',
    'G5_5_v1/g55.py': '52fa083c6486b9596c4a4f79eb354ff65dbfb415af09fd2f4dee14c032a1b914',
    'G5_5_v1/semantic55.py': '98da7f804f74a37ab1d0b147a8eed4480482ecedbc4d99f6e8a34e52129ce827',
}
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def save(name, data):
    with (OUT / name).open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')

def check(label, observed, expected):
    passed = observed == expected
    case['checks'].append(dict(label=label, observed=observed, expected=expected, passed=passed))
    if not passed:
        raise AssertionError(label)

def rejects(label, reason, fn):
    try:
        fn()
    except ValueError as err:
        check(label, str(err), reason)
    else:
        check(label, 'unexpectedly accepted', reason)

@contextmanager
def session(**kwargs):
    root = OUT / case['name']
    root.mkdir(mode=0o700)
    chain = [G55(root, **kwargs)]
    def recover():
        prev = chain[-1]
        seal = prev.end_stage()
        case['seals'].append(seal)
        prev.close()
        current = G55.resume(root, seal)
        chain.append(current)
        check('恢复至原期次', current.stage, seal['stage'])
        return current
    try:
        yield chain[0], recover
    finally:
        chain[-1].close()

A, B = 'inputs/shelf.csv', 'inputs/inventory.csv'
X, Y = 'work/count.csv', 'work/double.csv'
W, V = 'work/catalog.md', 'work/supplement.md'
P, I = '展陈', '馆内核查'
TASK = '核对借展清单。'
def amount(get, source):
    v = get(source, 'q7', 'count')
    return 'id,total\nqty,' + v

def twice(get, source):
    return 'id,doubled\npair,' + str(2 * int(get(source, 'qty', 'total')))

def stock(value, other='甲'):
    return 'id,count,area\nq7,' + str(value) + ',' + other + '\nr8,99,丙'

def use(source, *, stage=None, action=None):
    row = dict(path=source, first=2, last=2)
    if stage is not None:
        row['stage'] = stage
    out = dict(purpose=P, first=1, last=1, origins=[row])
    if action:
        out['action'] = action
    return out

def items(plan):
    return [i for b in plan['packets'] for i in b['items']]

def keep(packet, idx):
    refs = [k for k, r in packet['evidence'].items() if r['kind']=='current']
    return dict(id=idx, status='keep', cite=refs[:1], reason='合成回包，测试宿主校验。')

def run(g, jobs):
    result = g.run(jobs)
    case['runs'].append(dict(stage=g.stage, result=result, receipts={
        path: g.inspect(path)['receipt'] for path in jobs}))
    return result

def fields():
    jobs = {X:(amount,A), Y:(twice,X)}
    with session() as (g, recover):
        g.publish(1, {A:stock(13)}, TASK)
        t = run(g, jobs)
        check('首期两级执行', [t['executed'], t['changed']], [[X,Y],[X,Y]])
        check('重复调用不执行', run(g,jobs)['executed'], [])
        g = recover()
        moved = 'id,count,area\nr8,101,丙\nq7,13,丁'
        g.publish(2, {A:moved}, TASK)
        check('跨期回执先待核', g.review()['pending_calculations'], sorted(jobs))
        check('复核前不提供已核字段', all(not i['current_computation'] and
              'checked_inputs' not in i for i in items(g.prepare_review(P))), True)
        t = run(g, jobs)
        check('调行、他行及未用列变化仅核指定单元格',
              [[c[k] for k in ('target','identifier','field','changed')] for c in t['checks']],
              [[X, 'q7', 'count', False]])
        check('两级沿用正文', [t['executed'],t['changed']], [[],[]])
        r = g.inspect(X)['receipt']
        check('保留实算行与本期核对行', [r['stage'],r['checked_stage'],r['reads'][0]['line'],
              r['validated'][0]['line'], r['current_check'], r['can_authorize']], [1,2,2,3,True,False])
        g = recover()
        g.publish(3, {A:moved.replace('q7,13','q7,21')}, TASK)
        t = run(g, jobs)
        check('命中字段变化向下游传播', [t['executed'],t['changed'],
              [c['changed'] for c in t['checks']]], [[X,Y],[X,Y],[True,True]])
        check('下游实际值', g.read(Y), 'id,doubled\npair,42')
        check('旧稿仍取回旧值', g.read(Y,stage=1), 'id,doubled\npair,26')
        g = recover()
        check('恢复后无待核计算', [g.inspect(p)['receipt']['current_check'] for p in jobs], [True,True])

def same_value():
    with session() as (g, recover):
        files = {A:stock(17), B:'id,count,area\nq7,17,乙'}
        g.publish(1, files, TASK)
        run(g, {X:(amount,A),Y:(twice,X)})
        first = g.prepare_review(P)
        start = g.record_review(first,{})
        check('同一版意见可按票据取回', g.current_advice(P), start)
        stale = g.prepare_review(P, limit=62000)
        t = run(g, {X:(amount,B),Y:(twice,X)})
        check('同值换源只执行上游且不改正文', [t['executed'],t['changed']], [[X],[]])
        check('反向索引切换', [g.dependents(A),g.dependents(B)], [[],[X]])
        fresh = g.prepare_review(P)
        olditem, newitem = [next(i for i in items(plan) if i['path']==X) for plan in (first,fresh)]
        check('复核包的实际输入随回执切换', [i['checked_inputs'][0]['path'] for i in
              (olditem,newitem)], [A,B])
        check('同一正文不能复用旧意见', [first['ticket']!=fresh['ticket'],g.current_advice(P)], [True,None])
        rejects('旧计划不能回填', 'stale or altered review', lambda:g.record_review(stale,{}))
        g = recover()
        check('换源信息跨恢复保留', g.inspect(X)['receipt']['reads'][0]['path'], B)
        g.publish(2, files, TASK, access={B:[I]})
        pub = g.materials(P)
        check('撤权阻断同值稿和下游，共用表头的独立原件仍可见',
              [sorted(pub['sources']), sorted(pub['drafts']), pub['complete']], [[A],[],False])
        rejects('旧计算回执随输入撤权', 'restricted draft',lambda:g.inspect(X,stage=1,purpose=P))
        check('馆内用途仍可核对', sorted(g.materials(I)['drafts']), sorted([X,Y]))
        recover()

def directive(ident, effect, **extra):
    return dict(id=ident, issuer=extra.pop('issuer','owner'), purpose=P, action='show',
                effect=effect, text='借展要求 '+ident, **extra)

def policy():
    with session(authorities={'owner':10, 'staff':2}) as (g, recover):
        files = {A:stock(11)}
        g.publish(1, files, TASK, rules=[directive('a','allow'),directive('b','deny'),
                  directive('c','withdraw',issuer='staff',supersedes='b')])
        g.read(A)
        g.write(W,'可列入展陈。',uses=[use(A,action='show')])
        result = g.constraint('show',P)
        check('下级撤回无效，同级相反保留冲突',
              [result['status'],sorted(r['id'] for r in result['rules']),result['can_authorize']],
              ['conflict',['a','b'],False])
        p = g.prepare_review(P)
        b = p['packets'][0]
        a = g.record_review(p,{b['id']:[keep(b,'d1')]})
        check('冲突拦截维持建议', [a['items']['d1']['reason'],a['queues']['uncertain'],a['authorizations']],
              ['action restricted',['d1'],0])
        g = recover()
        g.publish(2, files, TASK, rules=[directive('d','withdraw',supersedes='b')])
        result = g.constraint('show',P)
        check('撤回一条后只保留独立允许，不能执行', [result['status'],result['can_authorize'],
              g.constraint('show',I)['status']], ['allow',False,'unknown'])
        rejects('跨期旧计划拒绝', 'expired review',lambda:g.record_review(p,{}))
        g = recover()
        g.publish(3, files, TASK, rules=[directive('e','deny',supersedes='a')])
        check('明确替换为禁止',g.constraint('show',P)['status'],'deny')
        g = recover()
        g.publish(4, files, TASK, rules=[directive('f','withdraw',supersedes='e')])
        check('撤回替换项不复活祖先',g.constraint('show',P)['status'],'unknown')
        recover()
def visibility():
    hidden, copied = 'inputs/inner.md', 'inputs/duplicate.md'
    secret = '借展柜编码 JQ-6798'
    source = 'inputs/visit.md'
    with session() as (g, recover):
        files = {hidden:secret, copied:secret+'\n附录', source:'展厅每周三开放。'}
        g.publish(1,files,TASK)
        g.read(source)
        g.write(W,'周三开馆。',uses=[])
        g.read(hidden)
        g.write(V,'内部借展柜待核。',uses=[])
        g = recover()
        g.publish(2,files,TASK+secret,access={hidden:[I]},rules=[
            dict(directive('z','allow'),text=secret)])
        pub = g.materials(P)
        plan = g.prepare_review(P)
        check('限制源、逐行副本和依读稿一并隐藏',
              [sorted(pub['sources']),sorted(pub['drafts']),pub['task'],pub['policies']],
              [[source],[W],'',[]])
        check('资料范围缺口明确',sorted(plan['gaps']),
              sorted(['incomplete-constraints','incomplete-task','incomplete-visibility']))
        check('用途材料和回包不含受限正文、路径及副本',
              [s for s in (secret,hidden,copied,V) if s in json.dumps([pub,plan],ensure_ascii=False)], [])
        rejects('历史原件受当前权限约束','restricted record',lambda:g.read(hidden,stage=1,purpose=P))
        rejects('旧稿受当前权限约束','restricted draft',lambda:g.inspect(V,stage=1,purpose=P))
        check('授权用途可读',g.read(hidden,purpose=I),secret)
        g = recover()
        g.publish(3,{source:files[source],hidden:'新公开版到馆说明。'},TASK,access={hidden:['*']})
        check('新公开版本可见',g.read(hidden,purpose=P),'新公开版到馆说明。')
        rejects('新授权不能追溯开放限制期版本','restricted record',lambda:g.read(hidden,stage=2,purpose=P))
        check('历史隐藏行未从增量材料带出',secret in json.dumps(g.prepare_review(P),ensure_ascii=False),False)
        recover()

def coverage():
    add, gone = 'inputs/notice.md', 'inputs/legacy.md'
    with session() as (g,recover):
        g.publish(1,{A:stock(3),gone:'例行闭馆通知。'},TASK)
        g.write(V,'按季更新图录。',uses=[])
        g.read(A)
        g.write(W,'登记三件。\n临展柜不外借。',uses=[use(A)])
        g = recover()
        g.publish(2,{A:stock(4),add:'补充公告\n'+'新增区域清单。'*650},TASK)
        plan = g.prepare_review(P,since=1)
        check('未声明行和其他稿件仍送核',
              sorted([i['path'],i['first'],i['last']] for i in plan['index'].values()),
              sorted([[W,1,1],[W,2,2],[V,1,1]]))
        check('有候选时仍保留独立增量与撤下项',
              sorted(x['kind'] for x in plan['packets'][0]['changes']), ['added','modified','removed'])
        review = g.review()
        case['review'] = review
        check('既有稿未进入事件候选，仍可能有底层提醒',
              [V in review['candidates'],V in review['native'],V in review['union']], [False,True,True])
        p = g.prepare_review(P,since=1,limit=1)
        check('无法投递逐条挂起', [p['complete'],p['gaps'],sorted(p['undelivered'])],
              [False,['undelivered items'],sorted(p['index'])])
        a = g.record_review(p,{})
        check('未投递项不自动通过',a['queues']['uncertain'],sorted(p['index']))
        p = g.prepare_review(P,since=1,limit=3200)
        check('超长依据省略仍有明细', [p['complete'],p['gaps'],len(p['omitted']),len(p['undelivered'])],
              [False,['unseen evidence'],3,0])
        b = p['packets'][0]
        missing = p['omitted'][b['id']][0]
        e = g.review_excerpt(p,missing,lo=1,hi=1)
        check('未投递的原件按行回查', [e['path'],e['text']], [add,'补充公告\n'])
        a = g.record_review(p,{b['id']:[keep(b,b['items'][0]['id'])]})
        check('材料残缺时维持建议仍待查', a['queues']['uncertain'],sorted(p['index']))
        b = plan['packets'][0]
        idx = b['items'][0]['id']
        a = g.record_review(plan,{b['id']:[keep(b,idx)]})
        check('遗漏回答与遗漏依据分开挂起', [a['items'][idx]['basis']['mode'],
              a['queues']['uncertain'],a['queues']['basis_open'],a['authorizations']],
              ['unexamined',sorted(set(plan['index'])-{idx}),sorted(plan['index']),0])
        rejects('同单重复回填拒绝','replayed review',lambda:g.record_review(plan,{}))
        free = 'work/visitor.md'
        g.write(free,'每月整理访客手册。',uses=[])
        more = g.prepare_review(P,since=1)
        check('无提醒的独立新稿仍在实际复核包',
              [free in g.review()['union'],any(i['path']==free and not i['alerted']
              for i in more['index'].values()),any(i['path']==free for i in items(more))], [False,True,True])
        recover()

def supplement():
    with session() as (g,recover):
        g.publish(1,{A:stock(19),B:stock(19,'乙')},TASK)
        g.read(A,lo=2,hi=2)
        g.write(W,'登记十九件。',uses=[use(A)])
        original = g.inspect(W)['uses']
        g = recover()
        g.publish(2,{A:stock(20),B:stock(19,'乙')},TASK)
        plan = g.prepare_review(P,since=1)
        rejects('历史来源不能作为本期补证','unknown, historical or restricted support',
                lambda:g.add_support(W,use(B,stage=1)))
        g.read(B,lo=2,hi=2)
        g.add_support(W,use(B))
        entry = g.inspect(W)
        s = entry['support'][0]
        check('事后补证独立记录且保留原声明', [entry['uses']==original,original[0]['origins'][0]['read'],
              s['current'],s['origins'][0]['declared'],s['origins'][0]['path'],s['confirmed'],s['can_authorize']],
              [True,True,True,False,B,False,False])
        rejects('补证前计划过期','stale or altered review',lambda:g.record_review(plan,{}))
        check('补证未销掉原始变更', W in g.review()['union'],True)
        g = recover()
        check('恢复后保留补证',g.inspect(W)['support'],entry['support'])
        g.publish(3,{A:stock(20),B:stock(22,'乙')},TASK)
        check('旧补证不再视为本期有效', g.inspect(W)['support'][0]['current'],False)
        p = g.prepare_review(P,since=2)
        d = items(p)[0]['declared'][0]
        hist = p['packets'][0]['evidence'][d['evidence']]
        check('回查游标之前的原版', [hist['stage'], hist['text'],d['same_text_now']], [1,stock(19),False])
        g.write(W,'登记十九件。')
        check('原文重写不复制补证', [g.inspect(W)['uses'],g.inspect(W)['support']], [original,[]])
        recover()

def unchecked():
    with session() as (g, recover):
        g.publish(1,{A:stock(13)},TASK)
        run(g,{X:(amount,A),Y:(twice,X)})
        g = recover()
        g.publish(2,{A:stock(15)},TASK)
        rejects('未核上游不可跳过','unchecked predecessor',lambda:g.run({Y:(twice,X)}))
        rejects('失败轨迹不可封存','closed or interrupted trajectory',lambda:g.end_stage())

def ambiguous():
    with session() as (g, recover):
        g.publish(1,{A:stock(9)+'\nq7,14,异'},TASK)
        rejects('重复主键不可定位字段','missing or ambiguous id',lambda:g.run({X:(amount,A)}))
        rejects('失败轨迹不可封存','closed or interrupted trajectory',lambda:g.end_stage())

if __name__=='__main__':
    if sys.version_info[:2]!=(3,12) or not (sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site):
        sys.exit('请使用 python3.12 -I -B -S probe55.py')
    OUT = Path(mkdtemp(prefix='attempt-',dir=HERE))
    src = Path(__file__).resolve()
    (OUT/'probe55.py.snapshot').write_bytes(src.read_bytes())
    pins = {k:digest(BASE/k) for k in PINS}
    if pins!=PINS:
        save('pin_mismatch.json',pins)
        sys.exit('冻结入口摘要不符')
    sys.path.insert(0,str(BASE/'G5_5_v1'))
    from g55 import G55
    cases = []
    for test in (fields,same_value,policy,visibility,coverage,supplement,unchecked,ambiguous):
        case = dict(name=test.__name__,checks=[],seals=[],runs=[])
        try:
            test()
        except Exception:
            case['error']=traceback.format_exc()
            print(case['error'])
        case['passed'] = 'error' not in case
        save(test.__name__+'.json',case)
        cases.append(case)
    summary = dict(directory=OUT.name, python=sys.version, command='python3.12 -I -B -S probe55.py',
        synthetic=True, models=0, script_sha256=digest(src), frozen_pins=pins,
        frozen_unchanged=all(digest(BASE/k)==v for k,v in PINS.items()),
        scenarios={c['name']:{'passed':c['passed'],'checks':len(c['checks'])} for c in cases},
        checks=sum(len(c['checks']) for c in cases), passed=sum(x['passed'] for c in cases for x in c['checks']),
        failures=[c['name'] for c in cases if not c['passed']])
    save('summary.json',summary)
    with (OUT/'SHA256SUMS').open('x') as manifest:
        for p in sorted(OUT.rglob('*')):
            if p.is_file() and p!=OUT/'SHA256SUMS':
                manifest.write(f'{digest(p)}  {p.relative_to(OUT)}\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    sys.exit(bool(summary['failures']) or not summary['frozen_unchanged'])

