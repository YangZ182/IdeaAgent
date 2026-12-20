from pathlib import Path
import json, numpy as np,pandas as pd
from itertools import product
from scipy.stats import beta
out=Path(__file__).resolve().parent
# Reuse frozen pool and order preparation only. No retriever, model or API execution.
ref=out.parent/'full_pool'
source=(ref/'compare.py').read_text(encoding='utf8')
exec(source.split('from sklearn.feature_extraction')[0])
out=ref.parent/'edge_test'
exec(next(line for line in source.splitlines() if line.startswith('coarse=')))
stored=pd.read_csv(ref/'scores.csv')
s=stored[(stored.scale=='Domain')&(stored.subset=='Main')]
orig=pd.read_csv(ref/'slates.csv').set_index(['query','method'])
assert len(s)==158*3
cases=[]
N=19999
for mode in [0,1]:
    rng=np.random.default_rng(20261220+mode)
    dist=np.zeros((N+1,2)); teams=[]
    for team in sorted(codes):
        qs=[q for q in orders if q.startswith(team) and dom[q]]
        cards=read(f'graph_snapshots/{team}/c.json')['cards']
        ids=[c['card_id'] for c in cards]
        maps=np.tile(np.arange(len(ids)),(N+1,1))
        def priority(i):
            return np.mean([orders[q].index(ids[i])/(len(orders[q])-1) for q in qs if ids[i] in orders[q]]),ids[i]
        for meeting in sorted({c['meeting_id'] for c in cards}):
            group=sorted([j for j,c in enumerate(cards) if c['meeting_id']==meeting],key=priority)
            for part in np.array_split(group,mode+1):
                if len(part)>1:
                    maps[1:,part]=part[rng.random((N,len(part))).argsort(axis=1)]
        change=np.zeros_like(dist)
        for q in qs:
            pool,adj=graphs[q[:7]]
            order=orders[q]
            idx=maps[:,[ids.index(i) for i in order]]
            assert np.all(np.sort(idx,axis=1)==np.sort(idx[0]))
            M=np.array([[y in adj[z] for y in ids] for z in ids],dtype=np.int8)
            loss=M[idx[:,0,None],idx]
            loss[:,0]=10
            j=loss.argmin(1)
            loss+=M[idx[np.arange(N+1),j,None],idx]
            loss[np.arange(N+1),j]=10
            k=loss.argmin(1)
            assert (j*k>0).all() and (j!=k).all()
            for meth,sel in [('Graph',[order[0],order[j[0]],order[k[0]]]),('Off',order[:3])]:
                assert sel==orig.loc[(q,meth),['first','second','third']].tolist()
            cats=np.array([coarse[topic[i]] for i in order])
            outside={coarse[t] for t in dom[q]}
            code=np.array([v if v not in outside and labels[q,i]['I']>=2 and labels[q,i]['R']<2 else '' for i,v in zip(order,cats)])
            def outcome(j,k):
                a,w,h=code[0],code[j],code[k]
                A=int(a!='')+((w!='')&(w!=a))+((h!='')&(h!=w)&(h!=a))
                B=((w!='')&(w!=cats[0])).astype(int)+((h!='')&(h!=cats[0]))
                return np.array([A,B]).T
            change+=outcome(j,k)-outcome([1],[2])
        change/=len(qs)
        teams.append(change[0])
        dist+=change/6
    obs=s.groupby(['team','method'])[['A','B']].mean().unstack()
    delta=np.column_stack([obs[z].Graph-obs[z].Off for z in 'AB'])
    assert np.allclose(delta,teams)
    np.save(out/('stratified.npy' if mode else 'within.npy'),dist)
    for n,test in enumerate('AB'):
        v=dist[1:,n];t=dist[0,n]
        count=min(sum(v>=t-1e-12),sum(v<=t+1e-12))
        signs=np.array(list(product([-1,1],repeat=6)))
        paired=np.mean(abs(signs@delta[:,n])>=abs(delta[:,n].sum())-1e-12)
        cases.append([mode,test,obs[test].Off.mean(),obs[test].Graph.mean(),t,paired,v.mean(),*np.quantile(v,[.025,.975]),count,min(1,2*(count+1)/(N+1)),beta.ppf(.975,count+1,N-count)])
res=pd.DataFrame(cases,columns='stratified test off on gain teamP nullMean lo hi tailCount permP upperTailMC'.split())
def holm(a):
    i=np.argsort(a); adj=np.empty(len(a))
    adj[i]=np.minimum(1,np.maximum.accumulate(np.array(a)[i]*np.arange(len(i),0,-1)))
    return adj
res['holm']=holm(res.permP.to_numpy())
res.to_csv(out/'tests.csv',index=False)
print(res.to_string(index=False))
