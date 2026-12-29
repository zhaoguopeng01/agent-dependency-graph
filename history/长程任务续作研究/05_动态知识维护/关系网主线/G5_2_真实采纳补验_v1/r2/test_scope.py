import sys,unittest
from pathlib import Path
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'r2'),str(H)]
from g52 import G52
from test_lineage import write,spec
from lineage import Lineage,key,fp
P='本周仅可观测四小时。'
R='物资台账按颜色分别编目。'
A='库房.md';B='批准件.md';W='说明.md';Q='逐字核对本周上限，交接许可，不能作为已完成的记录。'
class Scope(unittest.TestCase):
    def start(self,claim=R,observed=P,goal=Q,support=None):
        g=G52(scope='workspace')
        g.publish(B,1,observed)
        g.publish(A,1,support or claim)
        write(g,W,claim,'owner',q=goal)
        t=Lineage(g)
        t.approve(W,**spec(g,W,claim,[A]))
        self.x=g;self.t=t;self.r=g.x['actions'][key(W)]
        self.assertEqual(g.draft_state(self.r),'verified')
    def update(self,text,name=B):
        was=self.x.draft_state(self.r)
        self.x.publish(name,2,text)
        after=self.x.draft_state(self.r)
        self.assertEqual(after,'changed')
        old=fp(self.x.x)
        alerts=self.t.limit_context({key(W):was},[name])
        self.assertEqual(fp(self.x.x),old)
        self.assertTrue(all(x['needs_review'] and not x['can_authorize'] for x in alerts))
        self.assertEqual(self.x.draft_state(self.r),'changed')
        self.assertNotEqual(self.x.inspect_draft(W)['state'],'verified')
        return alerts
    def test_date_only_in_task(self):
        self.start()
        self.assertEqual(len(self.update('本周仅可观测三小时。')),1)
        with self.assertRaises(ValueError):self.t.approve(W,**spec(self.x,W,R,[A]))
        args=spec(self.x,W,R,[A,B])
        args.update(groups=[[0]],reason='交叉核对批准时长与台账编目，前者不约束后者')
        self.t.approve(W,**args)
        self.assertEqual(self.x.draft_state(self.r),'verified')
    def test_changed_units(self):
        self.start(claim='许可时长合计 240 分钟。',goal='核对本周时长。')
        self.assertTrue(self.update('本周仅可观测三小时。'))
    def test_goal_only_condition(self):
        self.start(goal='仅当本周采集满240分钟，物资台账才按颜色分别编目，未达时改用日期。')
        self.assertTrue(self.update('本周仅可观测三小时。'))
    def test_other_relative_time(self):
        self.start(observed='下月预计安装八台仪器。',goal='复核下月生产计划')
        self.x.publish(B,2,'下月预计安装九台仪器。')
        self.assertEqual(self.x.draft_state(self.r),'verified')
        self.assertFalse(self.t.limit_context({key(W):'verified'},[B]))
    def test_other_relative_time_conditional(self):
        self.start(observed='下月仅可安装八台仪器。',goal='复核下月生产计划')
        self.assertTrue(self.update('下月仅可安装九台仪器。'))
        self.assertEqual(self.x.draft_state(self.r),'changed')
    def test_changed_owner_source(self):
        self.start()
        self.update('物资台账不再按颜色编目。',A)
    def test_related_quantity(self):
        self.start(claim='本周观测事项需登记。')
        self.update('本周仅可观测三小时。')
    def test_task_only_number(self):
        self.start(goal='本周核对门店 1530。',observed='门店 1530 更新到四个批次。')
        self.update('门店 1530 更新到三个批次。')
    def test_changed_subject(self):
        self.start()
        self.update('本周仅可开放三小时。')
    def test_exceptions(self):
        self.start()
        self.update('本周所有项目禁止观测。')
    def test_cross_amendment(self):
        self.start()
        self.update('更正《库房.md》，本周所有记录都作废。','独立更正.md')
    def test_unknown_material(self):
        self.start()
        self.update('本周仅可观测三小时。','新约定.md')
    def test_zero(self):
        self.start()
        self.update('本周仅可观测零小时。')
    def test_changes_to_required_approval(self):
        self.start(observed='本周每个项目必须由三人复核。')
        self.update('本周每个项目必须由两人复核。')
    def test_incomplete_subject(self):
        self.start(support='本周放行后，物资台账按颜色分别编目。')
        self.update('本周仅可观测三小时。')
    def test_previous_review_does_not_resurrect(self):
        self.start()
        self.x.publish('否决.md',1,'本周所有项目已取消。')
        self.assertEqual(self.x.draft_state(self.r),'changed')
        self.update('本周仅可观测三小时。')
        self.assertEqual(self.x.draft_state(self.r),'changed')
    def test_history_legacy(self):
        from test_lineage import ReadTests,BASIS
        t=ReadTests();t.setUp();t.send();t.write()
        t.row().pop('work_text_hash')
        t.t.forget('next')
        self.assertEqual(t.write('标题\n'+BASIS,turn='U')[0]['line'],2)
if __name__=='__main__':unittest.main()
