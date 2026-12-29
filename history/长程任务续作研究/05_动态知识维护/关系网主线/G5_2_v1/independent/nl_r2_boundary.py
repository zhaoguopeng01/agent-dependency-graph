"""Check co-occurrence, timing, short matches and negation; no client."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from nl_r2_edges import pins,ReadTests,key,GOAL,BASIS,write,spec
def trial(label,old,append,phrase=BASIS):
    x=ReadTests();x.setUp()
    if phrase!=BASIS:
        x.g.publish('新规.md',1,phrase)
        write(x.g,x.first,'简报。'+phrase,'first')
        x.parent=x.g.owner_check(x.first,**spec(x.g,x.first,phrase,('新规.md',)))['key']
    if old:x.write(old,turn='OLD')
    x.send()
    arr=x.write(append,mode=('append' if old else 'set'))
    new=x.g._body14(key(x.second))
    assert new==old+append
    info=x.g.inspect_draft(x.second)
    tracked=key(x.second) in x.t.children.get(key(x.first),())
    x.g.retire_artifact(x.first)
    changes=x.t.impact([key(x.first)])
    return dict(case=label,read=phrase,before=old,add=append,actual=new,locations=[v.get('locations') for v in arr],
        bindings=[v['binding']for v in arr],tracked=tracked,initial=info['state'],automatic=bool(info.get('can_authorize')),
        affected=bool(changes),after=x.g.draft_state(x.row()))
def main():
    versions=pins()
    cases=[trial('existing-only','接手。'+BASIS,'其他：勿忘归档。'),
           trial('existing-plus-new','接手。'+BASIS,'新增。'+BASIS),
           trial('new-only','接手。',BASIS),
           trial('counterquote','','以下说法不适用。'+BASIS),
           trial('short','','取消观测。','取消观测。'),
           trial('modality','','本周已完成四小时观测。')]
    assert versions==pins()
    assert not any(t['automatic'] for t in cases)
    print(json.dumps(dict(pins=versions,cases=cases),ensure_ascii=False,indent=1))
if __name__=='__main__':main()
