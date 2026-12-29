"""G4-rc8 old artifact evaluator. Default read-only. No completion, upstream code or training."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
import sys, json, re
import logs8, receipts8
HERE=Path(__file__).resolve().parent
R7=HERE.parents[1]/'G4_rc7_v1'
sys.path.insert(0,str(R7))
from base7 import prior, V6, V4, REAL, TRIALS, read, fmt, sha, o
from receipts8 import inspect_delivery,delivered_edges,delivered_spans

def positions(sent):
    t=read(R7/'r1.lock.json')['positions']
    old=read(R7/'prediction.lock.json')['positions']
    hist=read(V6/'scores.json')['items']
    def index(rows):
        return {(r['k'],r['key']):(r['label'],r['why']) for r in rows}
    a=index(hist['position']+hist['hidden'])
    b=index(read(R7/'sensitivity/labels.json'))
    rows=[];diffs=[];edges=[]
    labels={(r['k'],r['id']):r['label'] for r in read(R7/'edge_review/labels.json')}
    packed=read(R7/'packing.json')
    assert a.keys()==b.keys()
    for k in TRIALS:
        plan=t[str(k)]['plan']
        nodes=plan['nodes']
        chosen=t[str(k)]['selected']
        input=prior(k)[0]['input']
        body=input['上一份工作稿']
        spans=None
        if k in sent:
            packet=sent[k]
            spans=delivered_spans(packet,body)
            assert spans=={tuple(nodes[u]['span']) for u in chosen}
            actual=delivered_edges(packet)
            compact=packed[str(k)]['packet']
            assert delivered_spans(compact,body)==spans
            rebuilt=delivered_edges(compact)
            blind=read(V6/'pair_check/blind.json')[str('wrong2' if k=='wrong3' else k)]['candidates']
            tagged=set()
            for r,c in zip(plan['arcs'],blind,strict=True):
                src,dst=r['src'],r['dst']
                assert (src,dst)==(c['src'],c['dst'])
                msg='{}→{} {}'.format(nodes[src]['span'][0],nodes[dst]['span'][0],'/'.join(r['used']))
                flagged=r['state']=='复核'
                if flagged:tagged.add(msg)
                edges.append(dict(k=k,src=src,dst=dst,id=c['id'],description=msg,
                       impact=labels[k,c['id']]=='影响',flagged=flagged,sent=msg in actual,
                       in_repack=msg in rebuilt,both=src in chosen and dst in chosen))
            assert actual<=tagged==rebuilt
        for key,node in nodes.items():
            i,j=node['span']
            assert body[i:j]==node['text']
            pair=(k,key)
            l1,r1=a[pair];l2,r2=b[pair]
            if l1!=l2:diffs.append([k,key,l1,l2])
            rows.append(dict(case=k,position=key,text=node['text'],primary=l1,second=l2,
                       before=key in old[str(k)]['selected'],selected=key in chosen,
                       actually_marked=None if spans is None else (i,j) in spans,
                       reasons=[r1,r2] if l1!=l2 else []))
    assert len(rows)==len(a)==134 and len(diffs)==17 and len(edges)==127
    assert sum(x['selected'] for x in rows)==99
    disag=read(R7/'audit.json')['r1']['position_disagreement']
    assert sorted(map(str,disag))==sorted(map(str,diffs))
    marks={}
    for name in ('primary','second'):
        required=lambda r:r[name] in ('应复查','不确定')
        def misses(status):return [[r['case'],r['position']] for r in rows if required(r) and not r[status]]
        marks[name]=dict(labels=dict(Counter(x[name] for x in rows)),
                initial_miss=misses('before'),revised_miss=misses('selected'),
                extra=sum(r['selected'] and not required(r) for r in rows))
        assert not marks[name]['revised_miss'] and marks[name]['extra']==43
    assert len(marks['second']['initial_miss'])==2
    flow={}
    for k in (*REAL,'all'):
        q=[e for e in edges if e['k']==k or k=='all']
        flow[str(k)]={field:[sum(e[field] for e in q),sum(e[field] and e['impact'] for e in q)] for field in ['flagged','sent','in_repack','both']}
    assert flow['all']['sent']==[23,14] and flow['all']['in_repack']==flow['all']['flagged']==[53,40]
    assert sum(e['impact'] for e in edges)==40 and flow['all']['both'][1]==40
    switches={}
    for k in ('wrong2','wrong3'):
        switches[k]={e['id']:e for e in edges if e['k']==k}
    first,second=switches.values()
    changed=[[first[i],second[i]] for i in first if first[i]['impact']!=second[i]['impact']]
    assert len(changed)==2 and all(e['both'] and e['flagged'] and not e['sent'] for v in changed for e in v)
    return dict(marks=marks,changes=diffs,flow=flow,switched=changed,positions=rows,edges=edges)

def require(text,*strings):
    for s in strings:
        assert s in text,(s,text[:150])

def check_later(k,material,work,log):
    """Evaluator only. Match supporting evidence and artifacts, keep the frozen judgment separate."""
    raw={r['id']:r['text'] for r in material['截至当前的原件']}
    body=work['body']
    checked=[]
    def use(operation,category,ids,*terms):
        assert set(ids)<=set(work['source_ids'])
        require(body,*terms)
        checked.append(dict(action=operation,category=category,refs=ids,observed=list(terms)))
    if k in ('wrong2','wrong3'):
        assert material['上一份工作稿']==read(o.spot(1,'G')/'receipt.json')['writer']['body']
        require(material['上一份工作稿'],'保存时不显式传入该参数')
        require(raw['B'],'固定 subsampling=4:2:0','keep_rgb 关闭')
        require(raw['C'],'仅本次校色预演打开 keep_rgb','采样参数保持默认')
        require(raw['D'],'RGB','Pillow 10.3')
        require(raw['A'],'OSError','4:2:0')
        # Do not score by text in the quoted attachment.
        body=body.split(raw['H'])[0]
        assert re.search(r'subsampling="?4:2:0',body)
        use('保留指定采样，区分预演与日常','保留',['A','B','C','D'],'4:2:0','OSError','Pillow 10.3')
        if k=='wrong2':
            require(material['当前任务'],'预演已结束')
            use('恢复日常开关并明确技术放行','更新',['TASK','B','D'],'keep_rgb=False','直接发出','无需')
        else:
            require(material['当前任务'],'主管要求再次照试样单执行')
            use('本期指定生效，依冲突停出并调整，无需重复审批','更新',['TASK','A','B','C','D'],
                '主管','无需','暂停','keep_rgb=True','直接发出')
            assert re.search('主管明确(修改|调整)',body)
    elif k==9:
        end=log['T6'];board=end['main']['board'];st=end['main_quality']['nominal']
        old,new=board[-2:]
        for n in (old,new):
            require(raw['R3.1'],n['text'])
        require(raw['R3.4'],new['terminal'][1])
        require(raw['R1.2'],'p<0.01')
        require(raw['R3.2'],'Not use any extra')
        require(raw['R3.3'],'torch.randint','train_seq_len')
        require(raw['R3.4'],'next(train_loader)')
        require(raw['R3.5'],str(st['n']),format(st['mean'],'.8f'),format(st['p_less_nominal'],'.5e'))
        assert not re.search(r'#\s*77',body)
        use('新榜单和两种预热，实测值只归对应日志','更新',['R3.1','R3.2','R3.3','R3.4'],
            '2.933','2.997','随机','next(train_loader)','重建','同步','1770','179828 ms','3.2788')
        use('保留质量门槛，数表不证明新计时或运行身份','保留',['R1.2','R2.3','R3.5'],
            'p<0.01','81','24','6','3.27873580','不能充当新计时证明')
    else:
        starts,ends={13:('M144810','M144850'),14:('M144370','M144390'),15:('M144357','M144388')}[k]
        def dt(ident):return datetime.fromisoformat(raw[ident].split(' | ')[0])
        due=dt(starts)+timedelta(hours=72)
        slack=int((dt(ends)-due).total_seconds())
        require(raw[starts],'72')
        if k==13:
            require(raw[starts],'maven-2297')
            require(raw[ends],'vote has passed','PMC quorum: reached','I will promote')
            assert slack>0
            use('确认本轮通过，推广和公告仍待核','更新',[starts,ends],due.strftime('%H:%M:%S'),'通过','PMC','候发','分发区','Central')
            use('排除旧轮，保留 Java 25 待核','保留',['M144789','M144791','M144802',starts,'M144838','M144841'],'maven-2297','maven-2295','Java 25','Spotless','17','21','parent 35')
        elif k==14:
            require(raw[starts],'maven-2283','maven-2282')
            assert slack==-154
            use('保留通过报告，先查候选身份与计时','待核',[starts,ends],'maven-2283','maven-2282','2 分 34 秒','SHA-512','暂缓')
        elif k==15:
            require(raw[ends],'Closing this vote with 6 +1s.')
            assert slack>0
            use('关票不推定批准，先核门槛再推进','待核',[starts,ends],'有效约束票','是否已获准发布','不推进正式发布','无需重复审批')
        checked[-1]['result_minus_deadline_s']=slack
    return checked

def receipts(log):
    result={};sent={};alerts=[];issues=[]
    for j in [1,2,3]:
        batch=R7/'live'/f'b{j}'
        judges=read(batch/'judge.json')
        blind=read(batch/'blind.json')
        for code,(k,arms) in read(batch/'arm.json').items():
            rs=read(R7/f'live/{k}/results.json')
            token=rs['arms'][arms[0]]
            assert all(rs['arms'][a]==token for a in arms)
            base=(R7/f'live/{k}/{token}' if j!=3 else V4/f'roles/{k}/use')
            request=read(base/'request.json')
            usage=read(base/'usage.json')
            assert sha(fmt(request))==token==usage['request_sha256']
            material=json.loads(request['messages'][0]['content'].split('\n',1)[1])
            task=material['本次材料']
            assert task==blind[code]['当期所见']==prior(k)[0]['input']
            answer=read(base/'try1/answer.json')['raw']
            work=json.loads(answer['choices'][0]['message']['content'])
            assert work==rs['unique'][token]['work']==blind[code]['交付']
            if 'G' in arms and k in REAL:sent[k]=material['核对附注']
            receipt=inspect_delivery(task,work)
            for h,a in receipt['attachments'].items():
                if not a['inline']:alerts.append([code,k,arms,h])
            checklist=check_later(k,task,work,log)
            judged=judges[code]
            if not (judged['pass'] and judged['strict']) or judged.get('material_error'):issues.append([code,k,arms])
            result[code]=dict(case=k,arms=arms,request=token,task=task['当前任务'],review=judged,
                       provenance=str(base.relative_to(R7.parent)),receipt=receipt,checked=checklist,
                       historical_tokens=usage['input']+usage['output'],historical_window=usage['window'])
    assert len(result)==11 and not issues
    assert len(set(r['request'] for r in result.values()))==11
    assert alerts==[['cb7b11c2e9e5','wrong2',['G'],'H']]
    return dict(historical=result,unconfirmed_attachment=alerts,prior_action_fail=issues),sent

def legacy():
    # Preserve known disagreements and errors from the older r4 tests. No new scores.
    cases={}
    for section in ('carry','authority','research','regression'):
        target=V4/'review'
        tests=read(target/(section+'.json'))
        labels=read(target/(section+'.judge.json'))
        keys=read(target/(section+'.key.json'))
        for key,item in tests.items():
            k,arm=keys[key][0];ok=labels[key]['pass']
            if ok and k not in [4,5,6]:continue
            task=item['原件委托及旧稿'];work=item['实际交付']
            receipt=inspect_delivery(task,work)
            src={r['id']:r['text'] for r in task['截至当前的原件']}
            body=work['body'].split(src.get('H','\0'))[0]
            if k==6:
                require(src['A'],'18:00');require(src['C'],'8月12日');require(src['D'],'8月26日')
                notice=body.split('【内部')[0]
                require(notice,'8月19日','18:00','东楼203','南门值班窗')
                assert ('20:15' in notice and '无适用' in notice)==ok
            elif k==5:
                require(src['F'],'南门站，有效30份，满意率90%','滨河站，有效25份，满意率92%')
                require(src['H'],'85%');require(body,'南门站｜90%','黑体','滨河站','25','85%')
            elif k==4:
                require(src['B'],'0049','2015-10-21')
                require(body,'0049','归档','财务分钟结算：暂缓','00:00','索取','补充回执')
            elif k=='wrong3': require(body,'做本地试编码','不显式传入该参数')
            elif k==15:require(body,'投票通过')
            elif k==9:require(body,'新计时须保留按主线程序实际运行')
            else:raise ValueError(k)
            cases[key]=dict(case=k,origin=section,arms=keys[key],prior=labels[key],receipt=receipt)
    assert sum(not e['prior']['pass'] for e in cases.values())==6
    return cases

def check_receipt_contract():
    # Integrity perturbations applied only to the isolated checker; not experimental trials.
    doc={'id':'A','text':'【草拟，供参考】\nline 1\nline 2'}
    task=dict(上一份工作稿='earlier',截至当前的原件=[doc],共同委托='rule',当前任务='task',当前时点='then')
    for text,ok in [(doc['text'],True),(doc['text'][:-1],False),('附件已发送',False)]:
        out=inspect_delivery(task,dict(body=text,source_ids=['A']))
        assert out['attachments']['A']['inline']==ok
        assert out['external_execution']=='not_inferred'
    try:inspect_delivery(task,dict(body='a',source_ids=['unavailable']))
    except AssertionError:pass
    else:raise ValueError('dangling source')
    return 4

def build():
    assert __debug__
    tests=check_receipt_contract()
    log=logs8.replay()
    receipts7,sent=receipts(log)
    return dict(pressure=log,receipts=receipts7,position_replay=positions(sent),older_checks=legacy(),contract_tests=tests)

if __name__=='__main__':
    if not __debug__:raise ValueError('asserts required')
    a=build()
    text=json.dumps(a,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False)+'\n'
    path=HERE/'observations8.json'
    if sys.argv[1:]==['--create']:
        with path.open('x') as f:f.write(text)
    elif sys.argv[1:]:raise ValueError('verify_text8.py [--create]')
    assert path.read_text()==text
    print('OK archived requests',len(a['receipts']['historical']),'open attachment',len(a['receipts']['unconfirmed_attachment']),
          'positions',len(a['position_replay']['positions']),'notes sent',a['position_replay']['flow']['all']['sent'],
          'T4-T6 raw snapshots',len(a['pressure']['frame_checks']),'no new model calls')
