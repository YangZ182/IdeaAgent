from decompose import *
from collections import defaultdict
from itertools import permutations
adj={}
for t in sorted(sl['query'].str[:6].unique()):
    for phase,prev in zip('bcd','abc'):
        conn=defaultdict(set)
        for e in read(p/f'graph_snapshots/{t}/{prev}.json')['edges']:
            x,y=e['source_id'],e['target_id']
            conn[x].add(y);conn[y].add(x)
        adj[t+phase]=conn
label=pd.read_csv(p/'six_team_v3/labels_joined.csv').set_index(['query','card'])
pool=[]
for q,d in r[r.method=='Rule'].groupby('query'):
    k=kw[q]['bm25'];v=vec[q]['methods']['vector']['selected_ids']
    order=sorted(k+sorted(set(v)-set(k)),key=lambda i:-((1/(2+k.index(i)) if i in k else 0)+1/(2+v.index(i))))
    forbidden={categories[t] for t in win.loc[q,'domains']}
    priority=list(d.domain)
    conn=adj[q[:7]]
    for use in [False,True]:
        chosen=order[:1]
        for field in priority:
            sub=[i for i in order if i not in chosen and cat[i]==field]
            chosen.append(min(sub,key=lambda i:len(conn[i].intersection(chosen)) if use else 0))
        if not use:assert chosen[1:]==list(d.card)
        valid=[pair for pair in permutations(order[1:],2) if [cat[i] for i in pair]==priority]
        assert tuple(chosen[1:]) in valid
        def hits(pair,cut):
            return sum(cat[i] not in forbidden and label.at[(q,i),'I']>=cut for i in pair)
        pool.append([q[:6],q,int(use),*chosen,len({frozenset(pair) for pair in valid}),int(set(chosen[1:])!=set(d.card)),hits(chosen[1:],2),hits(chosen[1:],3),max(hits(pair,2) for pair in valid),max(hits(pair,3) for pair in valid)])
pool=pd.DataFrame(pool,columns='team query edges anchor second third options changed hit top best2 best3'.split())
pool.to_csv(out/'within.csv',index=False)
g=pool.groupby(['team','edges'])[['hit','top','best2','best3']].mean()
g.to_csv(out/'within_team.csv')
print(g)
print(g.groupby(level=1).mean())
dd=g.xs(1,level=1)-g.xs(0,level=1)
a=dd[['hit','top']].to_numpy()
prob=(abs(np.array(list(product([-1,1],repeat=6)))@a)>=abs(a.sum(0))-1e-10).mean(0)
m=pd.DataFrame(dict(test=['hit','top'],delta=a.mean(0),p=prob,holm=np.minimum(1,np.maximum(2*min(prob),prob))))
print(m)
m.to_csv(out/'within_tests.csv',index=False)
print('Changed',pool.changed.sum(),'room',(pool[pool.edges==0].options>1).sum())

