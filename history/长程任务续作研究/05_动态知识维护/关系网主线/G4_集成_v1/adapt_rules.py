"""G4-A operators. Reuse the frozen incremental evaluator and additive ledger."""
from pathlib import Path
import sys
from core import Network

OLD=Path(__file__).resolve().parents[2]
P1=OLD/'C_P1_执行_v1/a'
A=OLD/'A_维护核验'
sys.path[:0]=[str(P1),str(A)]
from graph import Graph
from maintain import Ledger


class Conditions:
    def __init__(self,name):
        self.net=Network(name,'A')
        self.operator=Graph()

    def advance(self,event):
        n=self.net
        t=self.operator.t+1
        n.begin('prefix-'+str(t),t)
        values,trace=self.operator.step(event)
        context=(event.get('stage','draft'),event.get('aud','public'))
        results={}
        for item,reply in values.items():
            src=reply['sources']+reply['rules']+reply['supports']
            # Keep the qualification group even when it is incomplete.
            detail={'context':context,'alternatives':trace['observed'][item],
                    'parts':{k:reply[k] for k in ('sources','rules','supports')}}
            key=(item,'decision')
            n.put(key,{'value':reply['value'],'action':reply['action'],'issues':reply['issues']},
                  src,scope=detail,status='pending' if reply['issues'] else 'valid')
            record=n.record(key)
            results[item]={**record['value'],**record['scope']['parts']}
        delta=n.commit()
        return results,trace,delta


class SumStudy:
    def __init__(self):
        self.net=Network('original-development','A')
        self.operator=Ledger()

    def advance(self,t,obs):
        self.operator.advance(t)
        for x in obs:self.operator.ingest(x)
        self.net.begin('batch-'+str(t),t)
        for name,rec in self.operator.archive().items():
            refs=[src for v in rec['trace'].values() for src in v['sources']]
            self.net.put(tuple(name.split('.')),{k:rec[k] for k in ('B','M','direction')},refs,
                         status='valid' if rec['status']=='可用' else 'pending',scope=rec['trace'])
        return self.net.commit()
