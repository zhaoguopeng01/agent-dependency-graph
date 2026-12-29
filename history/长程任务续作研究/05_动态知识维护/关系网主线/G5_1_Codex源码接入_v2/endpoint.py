"""One disposable, loopback-only worker per thread. Synthetic inputs, no hidden SRS."""
import secrets,socketserver,json,re
from safe import check,sha
from pilot import now,compact
from local_r1 import READ
class Current:
    def __init__(self):
        self.latest={}
    def change(self,call,marker):
        if marker is None:return
        seq,prev,scope=re.match(r'^G51_v([0-9]+) supersedes=v([0-9]+) scope=([a-zA-Z0-9_-]+) ',marker).groups()
        old=self.latest.get(scope)
        if int(prev)!=(old[0] if old else 0) or int(seq)!=int(prev)+1:
            raise ValueError('noncontiguous receipt')
        self.latest[scope]=(int(seq),call,marker)
    def active(self,scopes):
        return [dict(anchor=call,text=msg) for key in sorted(set(scopes))
                if key in self.latest for _,call,msg in [self.latest[key]]]
class One(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        tic=now()
        try:
            frame=json.loads(self.rfile.readline(2048))
            check(secrets.compare_digest(frame.pop('ticket'),self.server.secret),'ticket mismatch')
            self.wfile.write(compact(self.server.process(frame,tic)).encode())
        except Exception as exc:
            self.server.errors.append((type(exc).__name__,str(exc)[:130]))
class Endpoint(socketserver.TCPServer):
    def __init__(self):
        super().__init__(('127.0.0.1',0),One)
        self.errors=[]
        self.view=Current()
        self.secret=secrets.token_hex(24)
        self.cache=None
    def attach(self,case,b,r):self.case,self.b,self.r=case,b,r
    def process(self,frame,tic):
        r=self.r
        check(set(frame)=={'thread','turn','call','queue'},'unexpected fields')
        check(frame['thread']==r['thread'] and frame['turn']==r['turn'],'wrong scope')
        if self.cache and self.cache[0]==frame:return self.cache[1]
        i=len(r['feed']);call='c_'+str(i)
        check(frame['call']==call and i<len(self.case.cmds),'unordered fixture output')
        out=dict(thread=r['thread'],turn=r['turn'],call=call,views=[])
        rec={};marker=None
        if r['track'] in ('plugin','tag'):
            # Values come only from released materials, never from future actions.
            check(bool(frame['queue'])==(self.case.cmds[i]==READ),'unbound queue read')
            marker,rec=self.case.evaluate(self.b,i,frame['queue'] or '')
            self.view.change(call,marker)
            out['views']=self.view.active([self.case.seen[-1]])
        elif r['track']=='guard':
            # Deliberately stale reply. The native gate must reject this response.
            out['call']='other_tool'
        r['feed'].append(dict(t=tic,frame=frame,record=rec,new=marker,views=out['views'],done=now()))
        self.cache=(frame,out)
        return out
