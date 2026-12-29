"""Freeze actor/assessor prompts, cases, rules and schedules before any enterprise prediction."""
from run import *
from allocate import save
from validate import verify_input,test_office
import random
def freeze():
 assert not LOCK.exists() and not(D/'runs').exists() and not(D/'ratings').exists()
 agent.check();verify_input();test_office()
 stream=random.Random(1812202602)
 cases=list(read(D/'allocation.json')['tasks']);stream.shuffle(cases)
 schedule=[]
 for key in cases:
    schedule+=[[key,a]for a in ['initial']+stream.sample(ARMS[1:],len(ARMS)-1)]
 judging=[[k,a,rev]for k,a in schedule for rev in (0,1)]
 stream.shuffle(judging)
 assert len(schedule)==len(set(map(tuple,schedule)))==162
 assert len(judging)==len(set(map(tuple,judging)))==324
 fixed=['fetch.py','db.py','index.py','inventory.py','pair_check.py','allocate.py','allocation.json','validate.py',
   'index.json','assessment/key.json','run.py','office.py','freeze.py','judge.py','score.py','protocol.md','../tc.lock.json','../recheck.py','../resume_tc.py']
 sig=(D/'assets/office.sqlite').stat()
 save(LOCK,dict(utc=now(),schedule=schedule,judging=judging,files={f:checksum(D/f)for f in fixed},index_signature=[sig.st_size,sig.st_mtime_ns]))
 print('locked',checksum(LOCK),cases)
if __name__=='__main__':freeze()
