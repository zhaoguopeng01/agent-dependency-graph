"""Retain both rejected pre-dispatch requests. No network or live invocation."""
from blind import *
import inspect
def confirm(d):
    assert digest(ROOT/'overflow.py')=='f7509b8012e3e00e7311effe5326815c578bc769fb72e5687e9fdb95b7f100ed'
    assert fmt(locked())+'\n'==LOCK.read_text() and tr.WAIT!=180
    # Unit reproduction with a terminal counter, never entering the provider code.
    client=tr.bridge.gpt_api.core
    saved=client.invoke;get=client.Rpc.get;dispatch=[]
    try:
        client.invoke=lambda **kwargs:dispatch.append(kwargs)
        tr.install();tr.install()
        for arm,kind in [('F','use'),('G','maintain')]:
            path=d/arm/kind
            assert sorted(str(p.relative_to(path)) for p in path.rglob('*') if p.is_file())==['request.json','try1/start.json']
            req=read(path/'request.json')
            x=read(path/'try1/start.json')
            assert x['sha256']==sha(fmt(req)) and x['identity']==tr.identity()
            args=make(inputs()['M3'],1,'')
            p,s=(final_prompt(args,None),OUTPUT) if arm=='F' else (Maintainer('M3').prepare(args),FORM)
            assert req==B.request('G',p,s)
            try:client.invoke(timeout=180)
            except ValueError as err:assert str(err)=='unexpected client'
            else:raise AssertionError()
        assert not dispatch
    finally:client.invoke=saved;client.Rpc.get=get
    return dict(issue='double install in overflow.py independent 14 15',error='unexpected client',
       before=180,after=tr.WAIT,stub_calls=len(dispatch),identity=tr.identity(),outcome='两组均在原调用入口前失败，无模型应答。原件单独归档，单进程只安装一次，使用锁定请求。')
if __name__=='__main__':
    origin=gate(15).parent;d=ROOT/'preflight15'
    assert not d.exists()
    outcome=confirm(origin)
    origin.rename(d)
    put(ROOT/'preflight15.json',outcome)
    print(confirm(d))
