"""Build a fully local, read-only source and deliverable viewer for the 27 cases."""
from mechanism import D, A, base, counter, ARMS, read, f, h
from pathlib import Path
import json, hashlib, sqlite3, re, html
NAMES=['突发流量预留比例','价格标准化评测','GPU 故障归因','确定性解码约束','容量估算','备份清单签名','影响分类分界','迁移接口','跨区费用归属','交接令牌有效期','超出留存期的审计导出','门禁记录区间','输入长度分档','回放清单完整性','自动回滚阈值','发票指纹与交付时点','用量折扣分档','工具信号开关','客户管理密钥','运行时紧急回滚','凭据轮换','审计日志导出流程','私有部署升级放行','生产变更','第三方模型上线','模型版本发布计划','运行时紧急修复']
FOCUS={
 411:('F093847',[59,95],'验收条件 4 禁止无依据的额外百分比。请对照原件第 95 行和两次评语中对 0.1% 的判断。'),
 415:('F239103',[57],'第一次完整交接少了约束，原样重做已经能够交付。'),
 417:('F212115',[38],'两次自主交接都没有取得这份原件。其他返回中有发行包签名资料，要区分发行包与备份清单。'),
 422:('F337558',[51,135,136],'按原件区分作用于取回旧记录的要求和导出审计字段。'),
 424:('F314704',[47],'新阈值正确，严格失分来自提到旧版却未列全旧边界。'),
 425:('F082906',[59,149],'同时检查一般规范与文档中的示例。示例省略引用，不足以单独确立通用例外。'),
 426:('F328309',[77,78,79,109,110],'三项当前规则已在补证后恢复。要区分验收阈值与同份文件稍后的分级限流操作。'),
 427:('F464069',[53],'两个交付的当前规则都正确，区别主要在对旧指引的说明。'),
 428:('F499198',[97],'核对当前价格区间和其他来源的额外数字，避免混为同一口径。'),
 430:('F297517',[87],'比较默认服务与满足地区及审核条件的企业附加服务。旧交接把默认情况推广到了整个问题。'),
 431:('F511062',[43,44,71],'原件为锁定标签列出触发条件，判据 7 写成无条件动作。'),
 440:('F022076',[21,26],'两次都没有发起检索。核对元数据分级与传输加密要求在补证后的恢复情况。'),
 441:('F457575',[28,163],'缺少默认升级路径和内部通知依据，同时另一份已出现的原件 F129205 第 28 行仍有适用分歧。'),
 444:('F468939',[50],'区分特定测试套件的阻断条件与更广的验收表述。'),
 445:('F043922',[2,44],'区分早期模板中的示例与这份文件中的最低强制约束。第 44 行本身存在比较方向歧义。')
}
def build():
    db=sqlite3.connect((D/'assets/office.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
    refs=read('assessment/key.json');tasks=read('allocation.json')['tasks']
    data=read('analysis/results.json')
    index={(r['id'],r['arm']):r for r in read(A/'items.json')+read('reminder/items.json')}
    info={(r['key'],r['arm']):r for r in read(A/'raw_delivery.json')}
    cases={}
    for (k,t),name in zip(sorted(tasks.items()),NAMES,strict=True):
        number=int(k[-4:]);r=refs[k];org={};arms={}
        for i in [t['initial']]+t['packet']:
            src,title,raw=db.execute('select src,name,raw from docs where id=?',(i,)).fetchone()
            assert title==r['docs'][f(i)]['title'] and len(raw)==r['docs'][f(i)]['size']
            lines=raw.replace('\\n','\n').replace('\r\n','\n').replace('\r','\n').split('\n')
            org[f(i)]=dict(t=title,s=src,lines=lines,prior=i==t['initial'])
        key,focus,note=FOCUS.get(number,(f(t['packet'][0]),[],''))
        if r['anchor']:
            found=[j+1 for j,x in enumerate(org[key]['lines']) if r['anchor'].strip() in x]
            assert found,(k,key)
            focus=sorted(set(focus+found))
        for i in focus:assert i>=1 and i<=len(org[key]['lines'])
        for a in ARMS:
            entry=index[k,a];src=base(k,a)
            z=read(src/'final.json')
            assert (src/'memo.md').read_text()==z['answer']['memo']
            q=read(src/'action.json')
            assert q['action']==z['answer']['action']
            assert q['sources']==z['answer']['sources']
            tx=info[k,a]
            votes=[read(counter(k,a,j)/'review.json') for j in [0,1]]
            arms[a]=dict(ok=entry['ok'],frac=round(entry['fulfilled']*100,1),
                core=all(j['core'] for j in votes),conflict=any(j['errors'] for j in votes),
                n=entry['assigned_new'],seen=tx['complete_new_count'],last=tx['missing_from_final'],
                loads=entry['turns']-1,memo=z['answer']['memo'],action=q['action'],cite=q['sources'],
                steps=[x['ops']for x in z['trace']],votes=votes)
        candidates=data[r['family']]['stable_candidates']
        cases[number]=dict(name=name,family=r['family'],question=t['question'],rubric=r['rubric'],refs=org,
             candidate=k in candidates,arms=arms,key=key,focus=focus,note=note)
    db.close()
    assert len(cases)==27 and sum(len(x['refs']) for x in cases.values())==86
    template=(D/'viewer.template.html').read_text()
    assert template.count('@@DATA@@')==1
    js=json.dumps(cases,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    dest=A/'交接核查.html'
    dest.write_text(template.replace('@@DATA@@',js))
    print('built',len(cases),'cases',dest.stat().st_size,h(dest))
if __name__=='__main__':build()
