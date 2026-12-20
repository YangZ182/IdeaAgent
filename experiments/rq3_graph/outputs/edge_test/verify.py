from pathlib import Path
import numpy as np,pandas as pd
from itertools import combinations
p=Path(__file__).resolve().parent
src=(p/'matched.py').read_text(encoding='utf8')
exec(src[:src.index('def half')])
rng=np.random.default_rng(74261)
summary=pd.read_csv(out/'matched.csv')
report=[]
for tight in (False,True):
    draws=np.zeros((250000,2))
    for row in sl[sl.method=='Graph'].itertuples():
        q=row.query; order=orders[q]
        old={row.second,row.third}
        rank={x:i+1 for i,x in enumerate(order)}
        def key(a):
            return len(set(a)-set(order[:3])),sum(rank[i] for i in a) if tight else 0
        def score(i):
            field=coarse[topic[i]]
            if labels[q,i]['R']>=2 or labels[q,i]['I']<2 or field in set(map(coarse.get,dom[q])):return None
            return field
        choices=[]
        for pair in combinations(order[1:],2):
            if key(pair)!=key(old):continue
            areas=[score(i) for i in (row.first,*pair)]
            choices.append([len(set(areas)-{None}),sum(c not in (None,coarse[topic[row.first]]) for c in areas[1:])])
        draws+=np.asarray(choices)[rng.integers(len(choices),size=len(draws))]/counts[q[:6]]/6
    for i,z in enumerate(summary[summary.tight==tight].itertuples()):
        est=np.mean(draws[:,i]>=z.on-1e-10)
        assert abs(est-z.upper)<5*np.sqrt(z.upper*(1-z.upper)/len(draws))
        assert abs(z.off-draws[:,i].mean())<5*draws[:,i].std()/np.sqrt(len(draws))
        report.append([tight,z.test,z.upper,est])
print(report)
pd.DataFrame(report,columns=['tight','test','exactUpper','simulationUpper']).to_csv(out/'verification.csv',index=False)
for pdf in out.glob('*.pdf'):
    data=pdf.read_bytes()
    assert data.startswith(b'%PDF') and data.strip().endswith(b'%%EOF')

