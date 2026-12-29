"""Exact unconditional power of a two-sided, exact paired sign/McNemar test.
One independent project yields one paired binary outcome per competing method.
These are design scenarios, not study observations.
"""
import csv
from math import fsum
from pathlib import Path
from functools import lru_cache

def binom(n,p):
    # Weights are scaled to the mode to avoid underflow when n is large.
    mode = int((n+1)*p)
    weights = [0.] * (n+1)
    weights[mode] = 1.
    for k in range(mode,0,-1):
        weights[k-1] = weights[k] * k/(n-k+1) * (1-p)/p
    for k in range(mode,n):
        weights[k+1] = weights[k] * (n-k)/(k+1) * p/(1-p)
    total = fsum(weights)
    return [w/total for w in weights]

@lru_cache(None)
def lower_critical(m,alpha):
    total = 0.
    for i,p in enumerate(binom(m,0.5)):
        total += p
        if 2*total > alpha:
            return i-1
    raise AssertionError()

@lru_cache(None)
def conditional_power(m,win_given_discordance,alpha):
    cutoff = lower_critical(m,alpha)
    if cutoff < 0:
        return 0.
    masses = binom(m,win_given_discordance)
    return fsum(masses[:cutoff+1]) + fsum(masses[m-cutoff:])

def power(n,delta,discordance,alpha=.05):
    assert 0 <= abs(delta) < discordance < 1
    r = (1+delta/discordance)/2
    return fsum(p * conditional_power(m,r,alpha) for m,p in enumerate(binom(n,discordance)))

if __name__ == '__main__':
    assert lower_critical(5,.05) == -1 and lower_critical(6,.05) == 0
    assert abs(power(6,.1,.2)-(.15**6+.05**6)) < 1e-12
    assert power(200,0,.2) <= .05
    out = Path(__file__).resolve().parent/'results'
    out.mkdir(exist_ok=True)
    with (out/'power_scenarios.csv').open('w',newline='') as f:
        w = csv.writer(f)
        w.writerow(['independent_projects','hypothetical_delta','discordance','alpha_two_sided','power'])
        for d,q in [(.10,.20),(.10,.30),(.05,.20)]:
            values = []
            for n in [24,50,100,150,200,250,300,400,600,800]:
                p = round(power(n,d,q),5)
                w.writerow([n,d,q,.05,p])
                values.append((n,p))
            print(d,q,values)
