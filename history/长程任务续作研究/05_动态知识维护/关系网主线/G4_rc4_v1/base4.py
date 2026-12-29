from pathlib import Path
import sys, json, time, re, hashlib, os
P=Path(__file__).resolve().parent
OLD=P.parent/'G4_纠偏_v1'
sys.path.insert(0,str(OLD))
import blind as o
from blind import Network,digest,read,put,sha,fmt,make,evidence,count,tr,B,OUTPUT,final_prompt,stepnum
from repair import AIM as SOURCE_POLICY
assert o.ROOT==OLD and Network is o.parent.domain.Network
def parent():
    for f,h in read(P.parent/'登记快照_v4.json')['核对'].items():assert digest(P.parent/f)==h
    assert o.fmt(o.locked())+'\n'==o.LOCK.read_text()
    for l in (OLD/'SHA256SUMS').read_text().splitlines():
        h,f=l.split('  ',1);assert digest(OLD/f)==h,f
    return digest(OLD/'SHA256SUMS')
def prior(kind):
    if kind=='wrong':return read(o.spot(1,'G')/'receipt.json')['writer']
    assert kind=='correct'
    d=read(OLD/'diagnostic/1/result.json')
    return d['unique'][d['hashes']['L']]['writer']
