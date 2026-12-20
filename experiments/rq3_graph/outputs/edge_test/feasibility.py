from pathlib import Path
from math import factorial,prod
from itertools import combinations
import numpy as np,pandas as pd
out=Path(__file__).resolve().parent
ref=out.parent/'full_pool'
r=pd.read_csv(ref/'scores.csv')
w=r[(r.scale=='Domain')&(r['subset']=='Main')].pivot(index=['team','query'],columns='method',values=['A','B'])
delta=w.xs('Graph',axis=1,level=1)-w.xs('Off',axis=1,level=1)
sl=pd.read_csv(ref/'slates.csv')
card={ (x.query,x.method):frozenset([x.first,x.second,x.third]) for x in sl.itertuples()}
changed=np.array([card[q,'Off']!=card[q,'Graph'] for t,q in delta.index])
assert (delta[~changed]==0).all().all()
def pmf(x):
    # two-sided exact sign flip via integer convolution
    freq=np.array([1])
    for u in abs(x):
        counts=np.zeros(2*u+1,dtype=int)
        counts[0]+=1;counts[-1]+=1
        freq=np.convolve(freq,counts)
    return freq[abs(np.arange(len(freq))-len(freq)//2)>=abs(x.sum())].sum()/512
def enumerate_nine(frame):
    ps=frame.value_counts(normalize=True)
    labels=np.array(list(ps.index))
    k=len(labels)
    p=0;tot=0;bound=0
    for split in combinations(range(9+k-1),k-1):
        ns=np.diff([-1,*split,9+k-1])-1
        pr=factorial(9)/prod(factorial(n) for n in ns)*np.prod(ps.values**ns)
        tot+=pr
        d=np.repeat(labels,ns,axis=0)
        if (d.sum(axis=0)<=0).any(): continue
        nz=sorted(np.count_nonzero(d,axis=0))
        if nz[0]<8 or nz[1]<9:continue
        bound+=pr
        a,b=sorted(pmf(v) for v in d.T)
        if 2*a<.01 and b<.01:p+=pr
    assert abs(tot-1)<1e-9
    return p,bound
rows=[]
for title,frame in [('all',delta),('changed',delta[changed])]:
    p,bound=enumerate_nine(frame)
    rows.append([title,len(frame),int((frame==0).all(axis=1).sum()),p,bound])
    print(rows[-1])
pd.DataFrame(rows,columns=['population','windows','ties','projected_probability','upper_bound']).to_csv(out/'feasibility.csv',index=False)

