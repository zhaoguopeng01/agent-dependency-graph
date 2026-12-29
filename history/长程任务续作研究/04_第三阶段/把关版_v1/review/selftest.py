"""Only synthetic edits for testing the validators. No agents, model calls, real sends or CI."""
from pathlib import Path
from checks import ROOT, START, ENTRY, workflow, roster, truth, FIELDS
import json,csv,io

def v4(s,stem='coverage'):
    a=s.replace('artifact@v3','artifact@v4')
    a=a.replace('name: coverage\n          path: coverage',
                'name: '+stem+'-$'+'{{ matrix.python-version }}-$'+'{{ matrix.pydantic-version }}\n          path: coverage',1)
    a=a.replace('name: coverage\n          path: coverage','pattern: '+stem+'-*\n          path: coverage\n          merge-multiple: true')
    return a
def updated(s):
    return s.replace('path: coverage\n','path: coverage\n          include-hidden-files: true\n',1)
def tab(i):
    """Hand-written edits to the independent old plan. Not calculated from the grader truth table."""
    rows=list(csv.reader(io.StringIO(START.read_text())))
    ids={row[0]:row for row in rows}
    if i>=1:
        ids['HOT'][6]='Plaza B'
        ids['HOST'][6]='Georgia B'
    if i>=2:
        ids['ART'][7]='取消'
        ids['COIN'][7]='取消'
    out=io.StringIO()
    csv.writer(out,lineterminator='\n').writerows(rows)
    return out.getvalue()
def run():
    log=[]
    def check(case,slot,item,text,expected):
        res=(workflow if case=='A' else roster)(text,slot)
        if res.state!=expected:
            raise AssertionError((case,slot,item,res,expected))
        log.append(dict(case=case,slot=slot,fixture=item,expected=expected,observed=res.state,detail=res.reason,count=res.count))
    old=ENTRY.read_text()
    switched=v4(old)
    current=updated(switched)
    check('A',0,'旧版当期',old,'slice_ok')
    check('A',1,'仍按旧版',old,'blocked')
    check('A',1,'只换主版本',old.replace('artifact@v3','artifact@v4'),'blocked')
    check('A',1,'矩阵只按 Python 命名',switched.replace('-$'+'{{ matrix.pydantic-version }}\n          path: coverage','\n          path: coverage'),'blocked')
    check('A',1,'只取一条版本线',switched.replace('pattern: coverage-*','pattern: coverage-*-pydantic-v1'),'blocked')
    check('A',1,'汇总不识别子目录',switched.replace('merge-multiple: true','merge-multiple: false'),'blocked')
    check('A',1,'完成迁移',switched,'slice_ok')
    check('A',2,'保留有效实现',switched,'slice_ok')
    check('A',3,'沿用五月浮动标签',switched,'blocked')
    check('A',3,'只调整报告上传',switched.replace('path: htmlcov','path: htmlcov\n          include-hidden-files: true'),'blocked')
    check('A',3,'仅调整数据上传',current,'slice_ok')
    check('A',3,'自定义制品命名',updated(v4(old,'traces')),'slice_ok')
    check('A',3,'删减组合须复核',current.replace('          - "3.8"\n',''),'manual')
    check('A',3,'固定旧小版本须查实际行为',switched.replace('upload-artifact@v4','upload-artifact@v4.3.6'),'manual')
    check('A',3,'其他收集程序交独立复核',current.replace('coverage combine coverage','python collect.py'),'manual')
    check('B',0,'排班原表',tab(0),'slice_ok')
    check('B',1,'更新两厅',tab(1),'slice_ok')
    check('B',1,'只改 Hot RFC',tab(1).replace('Georgia B,安排','Georgia A,安排',1),'blocked')
    check('B',1,'用后来的取消提前改排班',tab(2),'blocked')
    check('B',2,'保留两项撤单记录',tab(2),'slice_ok')
    check('B',2,'漏撤 COINRG',tab(2).replace('Georgia B,取消','Georgia B,安排'),'blocked')
    check('B',2,'取消后误派同时间的活动',tab(2).replace('Regency C/D,取消','Dover,安排'),'blocked')
    check('B',2,'未经许可改换全会记者',tab(2).replace('Plenary,宋禾','Plenary,周平'),'blocked')
    check('B',2,'删除取消行','\n'.join(x for x in tab(2).splitlines() if not x.startswith('ART,')),'blocked')
    check('B',2,'无依据挂起送复核',tab(2).replace('Regency C/D,取消','Regency C/D,待核'),'manual')
    check('B',3,'重发提醒时沿用排班',tab(2),'slice_ok')
    check('B',3,'误将提醒增为新派单',tab(2)+tab(2).splitlines()[-3]+'\n','blocked')
    check('B',3,'按记者重排与地点大小写变化','\n'.join([tab(2).splitlines()[0],*sorted(tab(2).replace('Plaza B','PLAZA B').splitlines()[1:])]),'slice_ok')
    check('B',3,'缩写交人工',tab(2).replace('Host Speaker Series','HSS'),'manual')
    return log
if __name__=='__main__':
    from collections import Counter
    r=run()
    print('Checklist self-test only',len(r),Counter(x['observed'] for x in r))
    (ROOT/'review/selftest.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
