from pathlib import Path
from itertools import combinations,product
from math import lcm
from collections import Counter
import pandas as pd,numpy as np
ref=Path(__file__).resolve().parent.parent/'full_pool'
src=(ref/'compare.py').read_text(encoding='utf8')
exec(src.split('from sklearn.feature_extraction')[0])
exec(next(s for s in src.splitlines() if s.startswith('coarse=')))
out=ref.parent/'edge_test'
sl=pd.read_csv(ref/'slates.csv')
s=pd.read_csv(ref/'scores.csv')
raw=s[(s.scale=='Domain')&(s['subset']=='Main')&(s.method=='Graph')].set_index('query')
teams=sorted(codes)
counts=Counter(raw.team)
den=lcm(*counts.values())
def half(dist,group):
    mass=Counter({0:1.})
    for team in group:
        nxt=Counter()
        for i,y in enumerate(dist[team]):
            if y:
                for j,w in mass.items():nxt[j+i*(den//counts[team])]+=w*y
        mass=nxt
    return mass
def tails(dist,goal):
    u=half(dist,teams[:3]);v=half(dist,teams[3:])
    idx=sorted(u)
    weights=np.array([u[i] for i in idx])
    assert np.isclose(weights.sum(),1) and np.isclose(sum(v.values()),1)
    upper=np.r_[weights[::-1].cumsum()[::-1],0]
    lower=np.r_[0,weights.cumsum()]
    rem=goal-np.array(list(v))
    return np.dot(list(v.values()),upper[np.searchsorted(idx,rem)]),np.dot(list(v.values()),lower[np.searchsorted(idx,rem,'right')])
rows=[];details=[]
for tight in [False,True]:
    distributions=[{t:np.array([1.]) for t in teams} for _ in 'AB']
    for row in sl[sl.method=='Graph'].itertuples():
        q=row.query;t=q[:6];order=orders[q]
        both=tuple(sorted(order.index(x) for x in [row.second,row.third]))
        assert row.first==order[0] and min(both)>0
        def budget(z):return (sum(i>2 for i in z),sum(z) if tight else None)
        possible=[z for z in combinations(range(1,len(order)),2) if budget(z)==budget(both)]
        assert both in possible
        exc=set(map(coarse.get,dom[q]))
        cats=[coarse[topic[x]] for x in order]
        ok=[cats[i] not in exc and labels[q,x]['I']>=2 and labels[q,x]['R']<2 for i,x in enumerate(order)]
        def evalpair(z):
            return len({cats[i] for i in (0,*z) if ok[i]}),sum(ok[i] and cats[i]!=cats[0] for i in z)
        assert evalpair(both)==tuple(raw.loc[q,['A','B']])
        vals=np.array([evalpair(z) for z in possible])
        details.append([tight,q,t,len(possible),*evalpair(both),*vals.mean(0),*np.ptp(vals,axis=0)])
        for k,dist in enumerate(distributions):
            dist[t]=np.convolve(dist[t],np.bincount(vals[:,k])/len(vals))
    for k,test in enumerate('AB'):
        dist=distributions[k]
        graph=raw.groupby('team')[test].sum()
        target=sum(int(graph[t])*(den//counts[t]) for t in teams)
        upper,lower=tails(dist,target)
        diff=np.array([(graph[t]-np.dot(dist[t],np.arange(len(dist[t]))))/counts[t] for t in teams])
        team_p=np.mean(abs(np.array(list(product([-1,1],repeat=6)))@diff)>=abs(diff.sum())-1e-10)
        rows.append([tight,test,target/den/6,target/den/6-diff.mean(),diff.mean(),sum(diff>1e-10),upper,min(1,2*min(upper,lower)),team_p])
data=pd.DataFrame(details,columns='tight query team choices A B expectedA expectedB spanA spanB'.split())
data.to_csv(out/'matched_windows.csv',index=False)
print(data.groupby('tight')[['choices','spanA','spanB']].apply(lambda z:(z>[1,0,0]).sum()))
tab=pd.DataFrame(rows,columns='tight test on off diff teams upper twoTail teamP'.split())
for col in ['twoTail','teamP']:
    ix=tab.sort_values(col).index
    tab.loc[ix,col+'Holm']=np.minimum(1,np.maximum.accumulate(tab.loc[ix,col].values*np.arange(4,0,-1)))
tab.to_csv(out/'matched.csv',index=False)
print(tab.to_string(index=False))
