from pathlib import Path
import hashlib, json, sys, threading, time
from collections import defaultdict
P=Path(__file__).resolve().parent
G=P.parent
sys.path.insert(0,str(G/'G4_rc8_v1'))
from codec8 import fmt,sha,pack,unpack,tokens
from maintain8 import UseNet,Archive,CommitLog,WATCH,assess
def obj(**props):return dict(type='object',properties=props,required=list(props.keys()),additionalProperties=False)
def arr(x):return dict(type='array',items=x)
STR={'type':'string'}
def enum(*k):return dict(type='string',enum=list(k))
WINDOW=475000
TOTAL=128000
OPEN=16384
ONE=4096
ARMS=('R','H','G')
def pin(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def fp(d):return sha(fmt(d))
def recent(branch):
    return next(((k,v) for k,v in reversed(list(branch.items())) if v),('',{}))
