"""No model calls. Synthetic office and exact-response reconstruction. Only temporary sandbox output."""
from handback import *
import guarded as gr,audit_guarded as au
from unittest.mock import patch
from tempfile import TemporaryDirectory
def fake_state(m,c,k):
    f=Office({'draft/check.txt':'AAA','draft/catalog.txt':'BBB'},{'out/record.txt':'old'},[])
    packs=['page number 1','page number 2'] if k=='R1' else []
    start=dict(inventory_hash=sha('mock'),parents=[],common=sha('test'),attached_sha=sha(fmt(packs)),
               incoming=['demo'],attached=['demo'] if packs else [],pages=len(packs),work_hash=sha(fmt(f.work)))
    return f,GUIDE+'\n当班委托\n重新提交记录。',start,packs
def simulate(mode,stages,planned,pages=0):
    with TemporaryDirectory(dir='/private/tmp') as d:
        def location(m,c,k):return Path(d)
        def infer(m,q,scheme,folder,cap):
            j=int(folder.name[-3:]);req=request(m,q,scheme,cap)
            last=scheme==LAST
            turn=stages[j-1]
            a=dict(status='work',ops=['read draft/'+turn+'.txt'],writes=[],reply='')
            if turn=='finish':
                a=dict(status='done',ops=[],writes=[dict(path='out/record.txt',text='ready')],reply='submitted')
            if last:
                assert turn=='finish' or turn in ('unable','malformed')
                a.pop('ops')
                if turn=='unable':a['status']='unable'
                assert '这是本轮最后一次文件交付机会' in q
            body=fmt(a) if turn!='malformed' else '{"status":"don'
            fake=dict(model=LM,done=True,message=dict(role='assistant',content=body),prompt_eval_count=200,eval_count=80,done_reason='stop')
            u=unwrap(m,fake)[1]
            t=460 if mode=='reserve' else 5
            rev=dict(**u,retries=0,request_sha256=sha(fmt(req)),wall=t)
            put(folder/'request.json',req)
            put(folder/'usage.json',rev)
            put(folder/'try1/start.json',dict(sha256=sha(fmt(req)),identity=dict(name=LM,digest=IDENT,server='0.40.23')))
            put(folder/'try1/answer.json',dict(raw=fake,wall=t))
            return body,rev
        with patch.object(gr,'state',fake_state),patch.object(au,'state',fake_state),patch.object(gr,'pathfor',location),patch.object(au,'pathfor',location),patch.object(gr,'infer',infer):
            k='R1' if pages else 'B1'
            z=gr.session('Q','S00',k)
            assert z['status']==planned and z['steps']==len(stages),z
            assert z['closing']==mode and z['pages_sent']==pages
            a=au.replay('Q','S00',k)
            assert a['status']==z['status']
            if planned=='done':assert z['work']['out/record.txt']=='ready'
if __name__=='__main__':
    test_guard()
    simulate('', ['check','catalog','finish'],'done')
    simulate('cycle', ['check','catalog','check','catalog','check','finish'],'done')
    simulate('cycle', ['check']*4+['unable'],'unable')
    simulate('cycle', ['check']*4+['malformed'],'invalid_final')
    simulate('cycle', ['check']*5+['finish'],'done',2)
    simulate('reserve', ['check','catalog','check','finish'],'over_budget')
    simulate('', ['finish','finish'],'done',2)
    print('neutral guard and artifact replays verified')
