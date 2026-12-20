from pathlib import Path
from collections import Counter
from itertools import product
from statistics import mean
import math,re,json
import pandas as pd,numpy as np
from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

out=Path(__file__).resolve().parent
fp=out.parent/'full_pool'
fresh=out.parent/'fresh'
p=Path(__file__).resolve().parents[2]/'artifacts/runs/rq3'
def read(path):
    return json.loads(path.read_text(encoding='utf8'))
kwold=read(p/'bm25_graph/rankings.json')
vold=read(p/'six_team_v3/retrieval/rankings.json')
labels=pd.read_csv(p/'six_team_v3/labels_joined.csv').set_index(['query','card'])
scores=pd.read_csv(fp/'scores.csv')
scores=scores[(scores.scale=='Domain')&(scores['subset']=='Main')].set_index(['query','method'])
slates=pd.read_csv(fp/'slates.csv').set_index(['query','method'])
def fuse(b,v):
    return sorted(b+sorted(set(v)-set(b)),key=lambda k:-((1/(2+b.index(k)) if k in b else 0)+1/(2+v.index(k))))
rows=[]
for q in scores.index.get_level_values(0).unique():
    base=fuse(kwold[q]['bm25'],vold[q]['methods']['vector']['selected_ids'])
    for m in ['Off','Graph']:
        sl=slates.loc[q,m].tolist()[-3:]
        if m=='Off':assert sl==base[:3]
        rows.append([q[:6],q,m,max(base.index(x)+1 for x in sl),*scores.loc[(q,m),['A','B']],sum(labels.loc[(q,x),'R']>=2 for x in sl)])
df=pd.DataFrame(rows,columns='team q method depth A B H'.split())
df.to_csv(out/'inputs.csv',index=False)
base=df[df.method=='Off'].set_index(['team','q'])
graph=df[df.method=='Graph'].set_index(['team','q'])
diff=graph[['A','B','H']]-base[['A','B','H']]
teams=sorted(set(df.team))
caps=[3,4,5,6,999]
z=np.stack([diff.mul(graph.depth<=cap,axis=0).groupby(level=0).mean().loc[teams].values for cap in caps],axis=1)
assert not z[:,0].any()
def cross(t):
    value=t[:,:,0]+np.minimum(t[:,:,2],0)
    choice=np.array([np.round(np.delete(value,i,axis=0).mean(0),12).argmax() for i in range(6)])
    return choice,t[np.arange(6),choice]
choice,held=cross(z)
null=np.array([cross(z*np.array(signs)[:,None,None])[1].mean(0) for signs in product([-1,1],repeat=6)])
pv=np.mean(abs(null[:,:2])>=abs(held.mean(0)[:2])-1e-11,axis=0)
thresholds=dict(zip(teams,[caps[h] for h in choice]))
cv=pd.DataFrame(held,columns=['A','B','H'],index=teams)
cv.insert(0,'limit',list(thresholds.values()))
cv.to_csv(out/'folds.csv')
print(cv)
result=pd.DataFrame(np.vstack([z.mean(0),held.mean(0)])+base[['A','B','H']].groupby(level=0).mean().mean().values,index=['Off','4','5','6','Graph','Held'],columns=['A','B','H'])
print(result)
print('p',pv)
result.to_csv(out/'summary.csv')
pd.DataFrame(dict(metric=['A','B'],p=pv,holm=np.minimum(1,np.maximum(2*pv.min(),pv)))).to_csv(out/'inference.csv',index=False)
bm=(Path(__file__).resolve().parents[2]/'scripts/bm25_graph_experiment.py').read_text(encoding='utf8')
exec(bm[bm.index('STOP='):bm.index('def csvsave')])
vectors={}
for f in (fresh/'vectors').glob('*.json'):
    x=read(f)
    vectors[x['kind'],tuple(x['utterances'])]=np.load(f.with_suffix('.npy'))
new=pd.read_csv(fresh/'results.csv').set_index('q')
depth={}
for q in read(fresh/'sample.json'):
    key=q['qid']
    snapshot=read(p/'graph_snapshots'/q['team']/(chr(ord(key[6])-1)+'.json'))
    docs={c['card_id']:[c['title'],c['description']]+[z['content'] for z in c['evidence']] for c in snapshot['cards']}
    txt=' '.join(line[3:] for line in q['discussion'].splitlines())
    kw=bm25(txt,{k:'\n'.join(a) for k,a in docs.items()})
    vec=vectors['query',tuple(q['discussion'].splitlines())]
    similarity={k:vec@vectors['passage',tuple(a)] for k,a in docs.items()}
    order=fuse(sorted([k for k in kw if kw[k]>0],key=lambda k:(-kw[k],k)),sorted(docs,key=lambda k:(-similarity[k],k)))
    assert q['off']==order[:3]
    depth[key]=max(order.index(i)+1 for i in q['on'])
new['depth']=pd.Series(depth)
new['limit']=new.team.map(thresholds)
new['keep']=new.depth<=new.limit
for col in ['A','B','rawB']:
    new[col+'_kept']=new[col]*new.keep
new.to_csv(out/'fresh_check.csv',index=True,encoding='utf-8-sig')
print(new[['depth','limit','keep','A','B','A_kept','B_kept']])
print(new.groupby('keep').B.value_counts())
