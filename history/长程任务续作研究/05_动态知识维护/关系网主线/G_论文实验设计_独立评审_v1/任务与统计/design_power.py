"""配对二元主终点的精确设计计算。仅 Python 标准库，无联网，无模型或实验输入。

python3 -B design_power.py --write    写入假设表
python3 -B design_power.py            校验假设表
python3 -B design_power.py --pair N W L   仅对单个冻结主对照作复核
"""
import argparse, json, math
from pathlib import Path
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
ALPHA=0.025
MAX_N=1750

def pmf(n,k,p):
    if k<0 or k>n: return 0.0
    if p==0.0: return float(k==0)
    if p==1.0: return float(k==n)
    v=math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)
    return math.exp(v+k*math.log(p)+(n-k)*math.log1p(-p))

def cdf(n,k,p):
    if k<0: return 0.0
    if k>=n: return 1.0
    return min(1.0,math.fsum(pmf(n,j,p) for j in range(k+1)))

def cp(n,k,error):
    """Clopper-Pearson 双侧区间，error 为双侧错误率。"""
    if n==0: return (0.0,1.0)
    def invert(k,target):
        a,b=0.,1.
        for _ in range(54):
            x=(a+b)/2
            if cdf(n,k,x)>target: a=x
            else: b=x
        return (a+b)/2
    return (0.0 if k==0 else invert(k-1,1-error/2),
            1.0 if k==n else invert(k,error/2))

def pair(n,w,l):
    assert n>0 and w>=0 and l>=0 and w+l<=n
    m=w+l
    p=cdf(m,m-w,0.5)
    q_int=cp(n,m,0.025)
    r_int=cp(m,w,0.025)
    corners=[q*(2*r-1) for q in q_int for r in r_int]
    return dict(n=n,wins=w,losses=l,ties=n-m,effect=(w-l)/n,one_sided_p=p,
                conservative_95_interval=[min(corners),max(corners)])

@lru_cache(None)
def critical(max_n):
    """最小临界胜数 k_m，k_m=m+1 表示无法拒绝。按精确整数比较 40*尾部计数<=2^m。"""
    assert ALPHA==1/40
    k=1
    tail=0
    vals=[k]
    for m in range(max_n):
        # 增加一次试验，固定旧阈值时越线的路径数
        tail=2*tail+math.comb(m,k-1)
        if 40*tail>2**(m+1):
            tail-=math.comb(m+1,k)
            k+=1
        assert 0<=40*tail<=2**(m+1)
        assert 40*(tail+math.comb(m+1,k-1))>2**(m+1)
        vals.append(k)
    return vals

def conditional(max_n,p):
    """给出 M=m 时的功效。用上一阈值的精确递推，浮点仅用于概率。"""
    ks=critical(max_n)
    vals=[0.0]
    for m in range(max_n):
        k=ks[m]
        if ks[m+1]==k:
            val=vals[m]+p*pmf(m,k-1,p)
        else:
            val=vals[m]-(1-p)*pmf(m,k,p)
        assert -1e-10<=val<=1+1e-10
        vals.append(min(1.,max(0.,val)))
    return vals

def curves(q,deltas,max_n):
    """M~Bin(n,q), W|M~Bin(M,(q+d)/(2q)). 按 M 到达的分布求精确混合。"""
    assert 0<q<=1 and all(-q<=d<=q for d in deltas)
    kernels={d:conditional(max_n,(q+d)/(2*q)) for d in deltas}
    estimates={d:[0.] for d in deltas}
    prob=[1.]
    for n in range(1,max_n+1):
        prob=[prob[0]*(1-q)]+[prob[m]*(1-q)+prob[m-1]*q for m in range(1,n)]+[prob[-1]*q]
        for d in deltas:
            estimates[d].append(math.fsum(a*b for a,b in zip(prob,kernels[d])))
    return estimates

def brute(n,q,d):
    """小样本通过直接枚举二项分布核查递推。"""
    p=(q+d)/(2*q)
    tot=0.
    for m in range(n+1):
        for w in range(m+1):
            tail_count=sum(math.comb(m,k) for k in range(w,m+1))
            if tail_count*40<=2**m:
                tot+=pmf(n,m,q)*pmf(m,w,p)
    return tot

def checks():
    assert critical(10)==[1,2,3,4,5,6,6,7,8,8,9]
    for q,d in [(.3,0),(.3,.15),(.2,.2),(.4,.10)]:
        x=curves(q,[d],40)[d]
        for n in (0,6,15,23,40):
            assert abs(x[n]-brute(n,q,d))<2e-12
    assert pair(80,6,0)["one_sided_p"]==1/64 or abs(pair(80,6,0)["one_sided_p"]-1/64)<1e-14
    assert pair(80,0,0)["one_sided_p"]==1.
    assert max(curves(.30,[0.],100)[0.])<=ALPHA+1e-12
    assert abs(cp(50,0,.05)[1]-(1-.025**(1/50)))<1e-12

def pilot(n,q,d):
    """只计算开发资源门槛 W>=2 且 W>L 的通过率，不作假设检验。"""
    a,b=(q+d)/2,(q-d)/2
    return sum(math.comb(n,w)*math.comb(n-w,l)*a**w*b**l*(1-q)**(n-w-l)
               for w in range(2,n+1) for l in range(n-w+1) if w>l)

def table():
    sample_sizes=[7,12,14,16,24,32,40,46,54,59,60,78,80,100,120,160,200,240,300,400]
    rows=[]
    for q in (.2,.3,.4):
        ds=(.05,.10,.15,.20)
        for delta,x in curves(q,ds,MAX_N).items():
            good=[i for i,v in enumerate(x) if v>=.80]
            thereafter=1+max(i for i,v in enumerate(x) if v<.80)
            rows.append(dict(discordance=q,delta=delta,first_n80=min(good) if good else None,
                             n80_through_max=thereafter if thereafter<=MAX_N else None,
                             power={str(n):round(x[n],6) for n in sample_sizes}))
    return dict(kind="assumed_scenarios_only",test="exact conditional McNemar, one-sided",
                alpha=ALPHA,max_n=MAX_N,power_rows=rows,
                pilot_w_ge_2_and_w_gt_l_n16_q30={str(d):round(pilot(16,.3,d),6) for d in (0,.05,.10,.15,.20)},
                zero_events_one_sided_95_upper={str(n):round(1-.05**(1/n),6) for n in (8,12,16,24,32,59,60,80,149,299)},
                zero_events_one_sided_975_upper={str(n):round(1-.025**(1/n),6) for n in (8,12,16,24,32,59,60,80,122,149,299)},
                minimal_wins={str(n):critical(80)[n] for n in (0,5,6,8,10,12,15,20,24,30,40,60,80)})

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--write",action="store_true")
    cli.add_argument("--pair",type=int,nargs=3,metavar=("N","W","L"))
    args=cli.parse_args()
    checks()
    if args.pair:
        print(json.dumps(pair(*args.pair),indent=2))
    else:
        result=table()
        path=ROOT/"assumptions.json"
        if args.write: path.write_text(json.dumps(result,indent=2)+"\n")
        else: assert json.loads(path.read_text())==result
        print("q delta first_n80 n80_through_max n=12   n=24   n=59   n=80")
        for row in result["power_rows"]:
            print(row["discordance"],row["delta"],row["first_n80"],row["n80_through_max"],
                  *(row["power"][str(n)] for n in (12,24,59,80)))
