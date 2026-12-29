"""Local graph-unit counterexamples, not tasks. No prompts or score files."""
import unittest
from structure11 import suggest

def parts(*texts):
    return [(str(i),s,True) for i,s in enumerate(texts)]

def pairs(*texts):
    return {(int(e['src']),int(e['dst'])) for e in suggest(parts(*texts))}

class Structure(unittest.TestCase):
    def test_controlled_heading(self):
        self.assertEqual(pairs('## 限于内部核查','高温告警已确认。','交给值班员。','## 其他事项','排班日期变更。'),{(0,1),(0,2)})
        self.assertEqual(pairs('## 信息列表','样本有效。','结果待录入。'),set())
        self.assertEqual(pairs('## 内部使用','### 一般说明','允许对外发布。'),set())
    def test_list_scope(self):
        x=suggest([('a','- **待核事项。',True),('b','** 参数尚待查明。',False),('c','请联系维护员。',False),('d','- 其他任务。',True)])
        self.assertEqual([(e['src'],e['dst']) for e in x],[('a','b'),('a','c')])
        self.assertEqual(pairs('- 设备已通电。','- 因此需要测试。'),set())
    def test_mentions(self):
        self.assertEqual(pairs('登记质量报告。','已通知班组。','该报告应存档。'),{(0,2)})
        self.assertEqual(pairs('登记第一份报告。','登记第二份报告。','该报告已归档。'),set())
        self.assertEqual(pairs('此前的测量结果。','本次该结果需要修订。'),set())
        self.assertEqual(pairs('登记质量报告。','另案处理。','该报告应存档。'),set())
    def test_pair(self):
        a,b='1. 现场标本。','2. 标准标本。'
        self.assertEqual(pairs(a,b,'前者留样。'),{(0,2)})
        self.assertEqual(pairs(a,b,'后者复核。'),{(1,2)})
        self.assertEqual(pairs(a,b,'上述两项需验收。'),{(0,2),(1,2)})
        self.assertEqual(pairs(a,b,'3. 其他样本。','两者需要处理。'),set())
    def test_not_by_proximity(self):
        self.assertEqual(pairs('修改设备配置。','电源正常。','查看参数。'),set())
        self.assertEqual(pairs('中午休息。','若失败，停止作业。'),set())
        self.assertEqual(pairs('## 档案','系统校验。','## 操作','若失败，暂停升级。'),set())
    def test_conditions(self):
        self.assertEqual(pairs('请先执行校验。','若失败，暂停升级。'),{(0,1)})
        self.assertEqual(pairs('先行复核清单。','再登记。'),{(0,1)})
        self.assertEqual(pairs('若达标，保留原设置。','否则复核。'),{(0,1)})
    def test_directions(self):
        self.assertEqual(pairs('实验延期。','因为环境尚未准备好。'),{(1,0)})
        self.assertEqual(pairs('温度过高。','据此延后观测。'),{(0,1)})
        self.assertEqual(pairs('根据【样品清单】完成登记。','样品清单：共五项。'),{(1,0)})
        self.assertEqual(pairs('A：依据B。','B：依据A。'),set())
    def test_source_binding(self):
        self.assertEqual(pairs('E：关键合同。','依据E，结算12项。'),{(0,1)})
        self.assertEqual(pairs('A：盒子。','B：盖。','依据A和B完成验收。'),{(0,2),(1,2)})
        self.assertEqual(pairs('A：盒子。','依据A和B完成验收。'),set())
        self.assertEqual(pairs('A：盒子。','A：盖。','依据A完成验收。'),set())
        self.assertEqual(pairs('A：盒子。','依据AA完成验收。'),set())
        self.assertEqual(pairs('A：盒子。','B：盖子。','该文报道B依据A。'),set())
    def test_scope_barriers(self):
        for s,t in [('上期指标更新。','本期该指标继续执行。'),
                    ('第1轮配置重启。','第2轮该配置已锁定。'),
                    ('v2.1 发布参数。','v2.2 该参数改变。'),
                    ('内部使用的测试报告。','对外发布该报告。'),
                    ('A：原件内容。','不能依据A。'),
                    ('A：原件已撤回。','依据A。'),
                    ('A：原件内容。','本次不再基于A处理。')]:
            with self.subTest(text=t):self.assertFalse(pairs(s,t))
        self.assertFalse(pairs('## 标记一','A：原件内容。','## 标记二','依据A执行。'))
        self.assertFalse(pairs('## 仅供内部','对外发布样品。'))
    def test_quote_and_denials(self):
        self.assertFalse(pairs('A：历史上撤回。','不能以A为准。'))
        self.assertFalse(pairs('A：原件。','B：原件。','依据A而非B执行。'))
        self.assertFalse(pairs('A：原件。','B：原件。','禁止依据A或B执行。'))
    def test_retracted_or_quoted(self):
        for t in ['他没有说依据A。','已经撤回，依据A。','认为“依据A”为反例。','禁止间接依据A。']:
            with self.subTest(text=t):self.assertFalse(pairs('A：审批结果。',t))
        self.assertFalse(pairs('旧版本的报告。','进入新版本。','该报告待修订。'))
        self.assertEqual(pairs('A: test','Based on A.'),{(0,1)})
    def test_malformed(self):
        for x in [[('a','a',True),('a','b',True)],[('a','  ',True)],[('','x',True)],[('a','x',1)],[('a',)]]:
            with self.assertRaises(ValueError):suggest(x)
    def test_schema_and_replay(self):
        a=parts('## 对外稿','样品已过检。','据此开展复核。')
        first=suggest(a)
        self.assertEqual(first,suggest(iter(a)))
        self.assertEqual(len({(e['src'],e['dst']) for e in first}),len(first))
        for e in first:
            self.assertEqual(set(e),set(('src','dst','kind','basis')))
            self.assertIn(e['kind'],('指代','操作前提','支撑','范围'))
            self.assertTrue(0<len(e['basis'])<=16)
            self.assertNotEqual(e['src'],e['dst'])

if __name__=='__main__':unittest.main()
