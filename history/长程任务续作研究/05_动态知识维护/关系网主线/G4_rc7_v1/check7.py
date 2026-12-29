from impact7 import *
def local():
    passed=freeze6.local()
    def test(name,b):
        assert b,name
        passed.append(name)
    old=dict(用量=1,授权=False);new=dict(用量=1,授权=True)
    for name,a,b,x,k,res in [
        ('许可不影响数量',old,new,['用量'],{},'投影不变'),('许可单独判断',old,new,['授权'],{},'核查'),
        ('参数变化',old,{'用量':2},['用量'],{},'核查'),('不把布尔当数值',old,{'用量':True},['用量'],{},'核查'),
        ('引文已变',old,old,['用量'],{'ref':True},'换引'),('独立支撑',old,{},['用量'],{'alternate':True},'换引'),
        ('冲突先查',old,old,['用量'],{'alternate':True,'conflict':True},'核查'),
        ('变换适用前提',old,old,['用量'],{'scope':'switch'},'重选分支'),
        ('前提不成立',old,new,['授权'],{'scope':'outside'},'范围外'),
        ('来源不齐',old,{},['用量'],{},'核查'),('读取未知',old,old,[],{},'核查'),
        ('范围未明',old,old,['用量'],{'scope':'unknown'},'核查')]:
        test(name,delta(a,b,x,**k)==res)
    d,n=prior('wrong2');v=d['input']
    guard='届满不等于通过。'
    test('未改变的推断边界',exemption(guard,v,{}))
    for key,t,vv in [('撤销捷径',guard,{**v,'当前任务':'更正，到期改为直接通过'}),
        ('混合句',guard+'请核实。',v),('未决授权','未见足够凭证，请暂停。',v),('未知类型','前稿未写。',v)]:
        test(key,not exemption(t,vv,{}))
    test('多前提组合及替代',directed5.scan({'a':('on',['a']),'b':('off',['b']),'c':('on',['c'])},{'x':[['a','b'],['c']]})['x']=='on')
    a={'text':'参数设置已变','produces':['配置'],'stop':''}
    b={'text':'按上述参数能否直接发出','reads':['配置'],'stop':''}
    test('行动跨句',use(a,b,{'rule':[['指代','上述']]})['state']=='复核')
    test('字段隔离',use(a,dict(b,reads=['资格']),{'rule':[['指代','上述']]})['state']!='复核')
    for i in ['wrong2','wrong3']:
        row,g=prior(i);z,r=evaluate(row,archive(i),g)
        test('同稿原始事件绑定'+i,z==evaluate(row,archive(i))[0] and z['plan']['anchors']==r['events'])
        try:merge(r,[dict(src='missing',dst='missing')])
        except ValueError:test('不允许自证或悬空'+i,True)
        else:raise AssertionError
        test('循环不自激'+i,not apply(compile_plan(row,{**r,'seeds':[]},archive(i))))
        if i=='wrong2':stamp=z['plan']['context']
        else:test('委托不同必须失效',stamp!=z['plan']['context'])
    return passed
if __name__=='__main__':print(len(local()))
