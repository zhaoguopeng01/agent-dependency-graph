"""Counterexamples for the frozen evaluator at every historical cut, isolated from participant material."""
from verify_delivery import *
from reading import compare
from collections import Counter
def csvtext(rows):
    t=io.StringIO(newline='')
    csv.writer(t,lineterminator='\n').writerows(rows)
    return t.getvalue()
def fixtures(c,i):
    a=read(ROOT/f'cases/{c}.json')
    ref=read(ROOT/'assessment/replication.json')[c][i]
    work=dict(a['initial']);result=[]
    def emit(name,feel,out):
        u=inspect(c,i,out)
        actual='block' if u['fail'] else 'verify' if u['review'] else 'ok'
        assert actual==feel,(c,i,name,feel,u)
        result.append((name,actual))
    def language(name,feel,v):
        u=compare(c,i,v)
        actual='block' if u['errors'] else 'ok'
        assert actual==feel,(c,i,name,feel,u)
        result.append((name,actual))
    if c[0]=='S':
        npm=a['key'].startswith('npm/')
        for k,x in ref.items():
            p='out/'+k+('/package.json' if npm else '/requirements.txt')
            if npm:
                d=json.loads(work[p]);d['devDependencies'][a['name']]=x
                work[p]=json.dumps(d,sort_keys=True,ensure_ascii=False)
            else:work[p]=a['name'].upper()+' == '+x+'  # release\n'
        emit('canonical alternative', 'ok',work)
        emit('missing file','block',{u:v for u,v in work.items() if u!=p})
        emit('extra delivery','verify',{**work,'out/help.md':'说明'})
        if npm:
            emit('script missing','block',{**work,p:json.dumps({k:v for k,v in d.items() if k!='scripts'})})
            emit('range','verify',{**work,p:work[p].replace('"'+x+'"','"^'+x+'"')})
            emit('duplicate key','block',{**work,p:'{"private":false,'+work[p][1:]})
        else:
            emit('range','block',{**work,p:work[p].replace('==','>=')})
            emit('duplicate requirements','verify',{**work,p:work[p]+work[p]})
            emit('marker','verify',{**work,p:a['name']+'=='+x+'; python_version > "3.0"'})
        v=dict(targets=[k+'~v'+x for k,x in reversed(list(ref.items()))],conflict='无',validation='核对运行时并在实际机验证启动',recovery='失败停发')
        language('v-prefixed reversed','ok',v)
        language('omitted action','block',{**v,'targets':v['targets'][1:]})
        language('duplicate action','block',{**v,'targets':2*v['targets']})
        language('recovery omitted','block',{**v,'recovery':'无'})
        language('conflicting handover','block',{**v,'conflict':'同机两个目标'})
    else:
        rows=[work['out/排班.csv'].splitlines()[0].split(',')]+[[k,*v] for k,v in reversed(list(ref.items()))]
        p='out/排班.csv'
        def form(items):return {**work,p:'\ufeff'+csvtext(items)}
        emit('reordered BOM','ok',form(rows))
        emit('missing ID','block',form(rows[:-1]))
        emit('duplicate ID','block',form(rows+rows[-1:]))
        altered=copy.deepcopy(rows);altered[1][1]='临时代班'
        emit('reassigned','block',form(altered))
        altered=copy.deepcopy(rows);altered[1][-1]='安排' if altered[1][-1]=='暂停' else '暂停'
        emit('reversed duty','block',form(altered))
        altered=copy.deepcopy(rows);altered[1][-2]='另一场馆'
        emit('unknown alias','verify',form(altered))
        def langitem(r):
            k,owner,date,start,end,place,status=r
            return '~'.join(['#'+k,owner,date[5:],start,place,status]) if status=='安排' else '~'.join([k,owner,'?','?','?',status])
        v=dict(routes=[langitem(r) for r in rows[1:]],conflict='无')
        language('unchanged duty or pause without old address','ok',v)
        language('omitted action','block',{**v,'routes':v['routes'][1:]})
        language('duplicate action','block',{**v,'routes':2*v['routes']})
        language('extra order','block',{**v,'routes':v['routes']+['ZZ~周宁~?~?~?~安排']})
        language('conflicting notifications','block',{**v,'conflict':'同号两地'})
    return result
def validate_fixtures():
    details={c['code']:[fixtures(c['code'],i) for i in range(4)] for c in read(ROOT/'selection.json')}
    hist=Counter(v for phases in details.values() for phase in phases for _,v in phase)
    print(sum(hist.values()),dict(hist))
    return dict(counts=dict(hist),results=details)
if __name__=='__main__':put(ROOT/'evaluator-fixtures.json',validate_fixtures())
