from controls6 import *
def locations(x,v,refs):
    body=v['上一份工作稿'];docs=locators(v,refs)
    seen={f['key'] for f in x['frames']}
    pos=anchors_count=refs_count=0
    for f in x['frames']:
        l,r,s=f['span']
        assert s==body[l:r] and (not f['title'] or f['title'] in seen)
        for a in f['atoms']:
            lo,hi,q=a['span'];assert body[lo:hi]==q and l<=lo<hi<=r
            for p,b,t in a['objects']+a['scope']+sum(a['roles'].values(),[])+sum(a['qualifiers'].values(),[]):
                assert lo<=p<b<=hi and t==body[p:b];pos+=1
        for src,i,j,m in f['refs']['mentions']:
            assert body[i:j]==m==src and src in docs;refs_count+=1
        for src,i,j,start,end,q in f['refs']['align']:
            assert body[i:j]==docs[src][start:end]==q;anchors_count+=1
    for a in x['edges']:
        assert {a['src'],a['dst']}<=seen and a['src']!=a['dst'] and a['reason']
    return dict(markers=pos,source_ids=refs_count,anchors=anchors_count)
def local():
    passed=[]
    def verify(key,q):
        assert q,key;passed.append(key)
    def f(s):return atoms(s,0)[0]
    verify('否定不表完成',f('尚未完成')['state']=='证据不足表述' and '完成表述' not in f('尚未完成')['qualifiers'])
    verify('先决与完成',f('完成后才能发稿')['state']=='有条件表述')
    verify('批准与否决',all(f(x)['state']=='否定或撤销表述' for x in ['未通过','未获批准','未授权']))
    verify('承诺和转述',{'转述','计划'}<=f('发件人表示将把制品推送至正式渠道')['qualifiers'].keys())
    verify('复合缺口','未证' in f('现有材料未证明这些条件已满足')['qualifiers'])
    verify('工作状态与恢复旧令','再次指定' not in directive({'当前任务':'请恢复模型状态和计时。','共同委托':''})['cues'])
    verify('内部与外部请求',all(not directive({'当前任务':x,'共同委托':'内部同事使用'})['internal_assessment'] for x in ['参数是否满足，能否对外发送？','技术条件是否满足，谁来发送？','能否批准外发编码文件？']))
    verify('重复位置',offsets('待核。待核。','待核',7)==[[7,9,'待核'],[10,12,'待核']])
    d,n=prior('wrong2');j,_=prior('wrong3')
    verify('同稿分支',d['input']['上一份工作稿']==j['input']['上一份工作稿'] and directive(d['input'])!=directive(j['input']))
    verify('低权威隔离',not locators(d['input'],['H','D']))
    r=infer(d,n);snap=sha(fmt(n.trace));verify('来源定位',locations(r,d['input'],d['refs'])['source_ids']>0)
    try:infer(d,n)
    except ValueError:verify('重复提交拒绝',sha(fmt(n.trace))==snap and not n._open)
    else:raise AssertionError('duplicate')
    s=deepcopy(d);s['conditions'][0]['start']+=1
    try:infer(s)
    except ValueError:passed.append('错位拒绝')
    else:raise AssertionError('offset')
    verify('不自动授权',all(x['status']=='pending' for k,x in n.fields.items() if '6/' in k[0]))
    verify('图重放',n.links_at(len(n.trace))==dict(n.links))
    for k in (4,5,6):
        d,n=prior(k);x=infer(d,n)
        verify('分路、局部范围或许可'+str(k),x==infer(d) and bool(x['edges']) and bool(x['selected']))
    verify('无绑定不臆连',not links([{'key':'a','span':[0,4,'手册说明'],'block':0,'heading':False,'title':None,'roles':[],'qual':[]}]))
    for k in (14,15):
        d,n=prior(k)
        verify('无前稿只用原件'+str(k),not infer(d,n)['selected'] and roles4.excerpts(d['input']) and assembly(k)['request']==read(V5/f'actions/{k}/result.json')['arms']['G']['request'])
    return passed
if __name__=='__main__':print(local())
