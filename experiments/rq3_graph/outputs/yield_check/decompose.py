from pathlib import Path
from itertools import product
from collections import Counter
import json,numpy as np,pandas as pd
out=Path(__file__).resolve().parent
root=out.parent
p=Path(__file__).resolve().parents[2]/'artifacts/runs/rq3'
def read(f):return json.loads(f.read_text(encoding='utf8'))
kw=read(p/'bm25_graph/rankings.json')
vec=read(p/'six_team_v3/retrieval/rankings.json')
sl=pd.read_csv(root/'full_pool/slates.csv')
win=pd.read_csv(root/'controlled/windows.csv',keep_default_na=False).set_index('query')
categories={x:k for k,g in enumerate(['BNVMH','CPE','S','LF']) for x in g}
lookup=pd.read_csv(root/'displays.csv',usecols=['card','topic']).drop_duplicates()
assert lookup.card.is_unique
cat={r.card:categories[r.topic] for r in lookup.itertuples()}
rows=[]
for q,g in sl.groupby('query'):
    k=kw[q]['bm25'];v=vec[q]['methods']['vector']['selected_ids']
    order=sorted(k+sorted(set(v)-set(k)),key=lambda i:-((1/(2+k.index(i)) if i in k else 0)+1/(2+v.index(i))))
    exclude={categories[t] for t in win.loc[q,'domains']}
    menus={z.method:[z.first,z.second,z.third] for z in g.itertuples()}
    assert menus['Off']==order[:3]
    quota=order[:1]
    for c in menus['Graph'][1:]:
        quota.append(next(i for i in order if i not in quota and cat[i]==cat[c]))
    menus['Quota']=quota
    alt=order[:1]
    while len(alt)<3:
        used={cat[i] for i in alt}
        alt.append(min((i for i in order if i not in alt),key=lambda i:(cat[i] in exclude,cat[i] in used)))
    menus['Rule']=alt
    for method,items in menus.items():
        assert len(set(items))==3 and items[0]==order[0]
        for j,c in enumerate(items[1:],2):
            rows.append([q[:6],q,method,j,c,cat[c],int(cat[c] not in exclude),int(cat[c]!=cat[items[0]])])
r=pd.DataFrame(rows,columns='team query method rank card domain cross novel'.split())
assert len(r)==158*5*2
r=r.merge(pd.read_csv(p/'six_team_v3/labels_joined.csv')[['query','card','I','R']],how='left',validate='m:1')
assert r.I.notna().all()
r['hit']=r.cross*(r.I>=2)
r['top']=r.cross*(r.I==3)
r['assoc']=r.hit*(r.R<2)
r['B']=r.assoc*r.novel
r['H']=(r.R>=2).astype(int)
r['A0']=r['I'].ge(2).astype(int)
r.to_csv(out/'cards.csv',index=False)
def rates(z,cols):
    w=z.groupby(['team','method','query'])[cols].sum().groupby(level=[0,1]).mean()
    for name in ['hit','top','assoc']:
        if name in w:w[name+'_rate']=w[name]/w.cross
    return w
w=rates(r,['cross','hit','top','assoc','B','H','A0'])
w.to_csv(out/'team.csv')
summary=w.groupby('method').mean()
summary.to_csv(out/'summary.csv')
print(summary.round(4).to_string())
assert np.isclose(summary.loc['Graph','B'],.5212884686688913)
def decompose(frame,name):
    x=frame.xs('Graph',level=1)
    y=frame.xs('Off',level=1)
    rate=name+'_rate'
    u=pd.DataFrame(dict(exposure=(x.cross-y.cross)*(x[rate]+y[rate])/2,quality=(x[rate]-y[rate])*(x.cross+y.cross)/2,total=x[name]-y[name]))
    u['outcome']=name
    assert np.allclose((u.exposure+u.quality).dropna(),u.dropna().total)
    return u
parts=pd.concat([decompose(w,k) for k in ['hit','top','assoc']])
parts.to_csv(out/'components.csv')
print(parts.groupby('outcome').mean().round(4))
tests=[]
for control,cols in [('Off',['cross','hit_rate','hit']),('Quota',['hit','top']),('Rule',['hit','top'])]:
    for col in cols:
        d=w.xs('Graph',level=1)[col]-w.xs(control,level=1)[col]
        assert d.notna().all()
        pv=np.mean(abs(np.array(list(product([-1,1],repeat=6)))@d.values)>=abs(d.sum())-1e-10)
        tests.append([control,col,d.mean(),(d>0).sum(),(d<0).sum(),pv])
t=pd.DataFrame(tests,columns='control metric diff wins losses p'.split())
k=t.p.sort_values().index
t.loc[k,'holm']=np.minimum(1,np.maximum.accumulate(t.loc[k,'p'].values*np.arange(len(t),0,-1)))
t.to_csv(out/'tests.csv',index=False)
print(t.round(4).to_string(index=False))
j=pd.read_csv(root/'fresh/judgments.csv',keep_default_na=False).set_index(['q','id'])
z=[]
for q in read(root/'fresh/sample.json'):
    for method,key in [('Graph','on'),('Off','off')]:
        for c in q[key][1:]:
            row=j.loc[q['qid'],q['map'][c]]
            valid=int(row.source not in ['X',row.domain] and row.domain!='X')
            z.append([q['team'],q['qid'],method,valid,int(row.good),int(row.good and row.grade==3)])
new=rates(pd.DataFrame(z,columns='team query method cross hit top'.split()),['cross','hit','top'])
new.to_csv(out/'fresh.csv')
print(new)
decompose(new,'hit').to_csv(out/'fresh_components.csv')

