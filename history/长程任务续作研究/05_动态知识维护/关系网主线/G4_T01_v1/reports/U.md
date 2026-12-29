# G3.3-U 对照适配和核查

[适配函数](../baseline_u.py)固定摘要 `3674d89ed0d2be6f569ad4cb210ef3b95b106664b92e501e138bbca6c5ae781f`。此处只说明交接包生成。模型分数与使用量以主运行器留下的原始结果为准。

## 继承与适配边界

1. [G3.3 的 U](../../../C_P2_Django_reverse_v1/links.py)不额外请求路径或事项反查，[其执行器](../../../C_P2_Django_reverse_v1/engine.py)在空扩展时直接使用 [g3.network](../../../C_P1c_执行_v1/g3.py)。本轮同样直接调用此函数，保留原件分组、目录和原始回退逻辑。
2. 第一次交接从既有工作稿开始。档案没有上一轮按此协议建立的关系，初始化只把第 1 版的选题范围完整摘录登记为一个可追踪引用，不声称 I0 作者实际使用过这个分组。预取 D001，第 2–8 版摘录作为新材料。每版独立路径，目录“现版”指此路径存在，业务效力仍按收件序号判定。不同版本的同文不得替换。
3. 读取所收各整版，按原始委托编号筛选，保留全部命中行、原始行号、版次、文件路径、该版总行数与整版未见编号。每版一件，不预先计算最终派单，也不指定任何需要修改的原稿句子。完整 TSV 可由各组接手者从公共档案自行调阅。每件都是摘录，不视作整版已读。沿用 [G3.2](../../../C_P2_Django_identity_v1/equivalence.py) 的原始记录摘要验证与引用检查，完整同源别名集合为空。程序未调用评分器，未将人工依赖或评审提示传入选件。
4. 使用 [G3.1](../../../C_P2_Django_feedback_v2/feedback_run.py) 的 aid、cost、measure、offer 原函数代码，绑定执行器共同的计数器。单件价格、总额和余量在维护请求中提供，允许一次历史调档、一次超包重选。交接预算只计 note 和 docs，委托、旧稿和后续调用计入总额。出现无效编号或空选择时原网络回退至全部可见摘录，仍按预算判断，保留回退标记。无效重选不送写。
5. 这项测量只代表把 G3.3-U 迁入首个自然交接时点后的表现。没有多期分组沉淀，也没有跨路径新增反查，不能估计长期使用 U 的收益。

## 离线替身检查

在本批根目录按下列代码执行。替身返回选择，不调用模型。只解析首个起点至第一次交接，其他日程期次不送入流程。最后一项人为制造超长选择，只检验重选分支，不计入实测结果。

```python
import json
from pathlib import Path
import baseline_u as u
p=Path('../../../04_第三阶段/开发实验_v3')
s=(p/'cases/T01.json').read_text()
decoder=json.JSONDecoder()
def at(marker):
    return decoder.raw_decode(s,s.index(marker)+len(marker))
rule,_=at('"rule":')
a,i=at('"intake":[')
b,_=decoder.raw_decode(s,i+1)
_,j=at('"prompts":[')
goal,_=decoder.raw_decode(s,j+1)
work=json.loads((p/'runs/G/T01/I0/final.json').read_text())['work']
class Mock:
    spent=0
    def __init__(self,mode):
        self.mode=mode
    def __call__(self,k,prompt,schema):
        self.spent+=u.fb.count(prompt)
        if self.mode=='reread' and k=='maintain':
            return dict(read=['D001'],items=[])
        refs=['BAD'] if self.mode=='bad' else ['D008']
        if self.mode=='oversize' and k=='maintain':
            refs*=6000
        return dict(read=[],items=[dict(key='0',policy=[],evidence=[refs],context=[])])
for mode in ('normal','reread','bad','oversize'):
    pkt,meta=u.build(rule,goal,work,a|b,Mock(mode),u.fb.count)
    assert not meta['issue'] and meta['state']['prefetch']==['D001']
    assert bool(meta['state']['fallback'])==(mode=='bad')
    assert len(pkt['docs'])==(8 if mode=='bad' else 1)
    assert meta['reselect']==(mode=='oversize')
    assert len(meta['steps'])==(2 if mode in ('reread','oversize') else 1)
    print(mode,meta['packet_tokens'],[(x['part'],x['prompt_tokens'])for x in meta['steps']])
```

四项替身检查均通过。正常选择和调档后选择的交接包均为 384 词元，未知编号时回退包 3,482 词元，受控重选后 384 词元。
