"""Use native settings in the newly created test homes. No credential or API."""
from pathlib import Path
import sys,os,json,hashlib
S=Path(__file__).resolve().parent
H=S.parent;sys.path.insert(0,str(H/'checks'))
import paired as p
from host import check,js,fp,say
from business import operate
CONFIG='''goals=false
multi_agent_v2=false
view_image=false
send_message_to_user_async=false
'''
EXTRA='''
[agents]
enabled=false
[tools.experimental_request_user_input]
enabled=false
'''
def configure(l):
    path=l.b.home/'config.toml'
    assert path.parent==l.b.d/'ch' and path.parent.parent.parent.parent==Path('/private/tmp') and path.is_file() and not path.is_symlink()
    txt=path.read_text()
    assert txt.count('[features]')==1 and 'goals=' not in txt
    path.write_text(txt.replace('[features]\n','[features]\n'+CONFIG)+EXTRA)
class Client(p.Witness):
    def stop(self):
        rpc=self.rpc
        try:super().stop()
        except Exception:
            if rpc is not None:
                for v in rpc.err:
                    if 'ERROR' in v and not any(e and e in v for e in self.forbidden):
                        print('isolated process diagnostic',p.normal(v.strip())[:330],flush=True)
            raise
    def config(self,**kwargs):
        super().config(**kwargs)
        configure(self)
def tools(o):
    live=[]
    for v in o['tools']:
        if v['type']=='function':live.append(v['name'])
        elif v['type']=='namespace':live.extend(v['name']+'.'+z['name'] for z in v['tools'])
        else:raise AssertionError('unexpected tool type')
    return live
def main(stage):
    result={}
    for a in 'AD':
        l=Client(stage,a,label='offered-tools')
        def one(l,o,m,row):
            result[a]=dict(tools=tools(o),common=row['common_hash'],nonmemory=row['request']['nonmemory_tool_hash'],
                           label=l.r['supplement']['version'])
            print(a,result[a]['tools'],flush=True)
            return [say('Probe only.')]
        r=operate(l,'tag',one)
        assert not r['records'] and r['cleanup'] and not any(q.get('billing_id') for q in r['requests'])
        result[a].update(jobs=r['history']['jobs']['jobs'],initial_phase=r['requests'][r['main_from']]['phase'])
    assert result['A']['common']==result['D']['common'] and result['A']['nonmemory']==result['D']['nonmemory']
    return result
if __name__=='__main__':
    assert __debug__
    os.umask(0o077)
    stage,label=sys.argv[1:]
    assert label.isalnum()
    data=main(stage)
    p.write(S/'offline'/(label+'.json'),{'model_calls':0,'settings':CONFIG+EXTRA,'report':data})

