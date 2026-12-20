from test_limit import *
from fractions import Fraction
import csv
# Independent enumeration using integer counts and rational fold averages
raw=list(csv.DictReader((out/'inputs.csv').open()))
r={(x['q'],x['method']):x for x in raw}
means={}
for t in teams:
    qs=[x['q'] for x in raw if x['team']==t and x['method']=='Graph']
    for cap in caps:
        allowed=[q for q in qs if int(r[q,'Graph']['depth'])<=cap]
        means[t,cap]=tuple(Fraction(sum(int(r[q,'Graph'][col])-int(r[q,'Off'][col]) for q in allowed),len(qs)) for col in 'ABH')
def fit(signs):
    selected=[]
    scores=[]
    for i,t in enumerate(teams):
        def value(cap):
            return sum((signs[j]*means[u,cap][0]+min(0,signs[j]*means[u,cap][2]) for j,u in enumerate(teams) if j!=i),Fraction())
        c=max(caps,key=value)
        selected.append(c)
        scores.append([signs[i]*m for m in means[t,c]])
    return selected,[sum(v)/6 for v in zip(*scores)]
fits=[fit(g) for g in product([-1,1],repeat=6)]
assert fits[-1][0]==list(thresholds.values())
assert np.allclose(np.array([m for k,m in fits],float),null)
pd.DataFrame(null,columns=['A','B','H']).to_csv(out/'refit_null.csv',index=False)
checks=[]
for j in range(2):
    dist=[v[j] for _,v in fits]
    obs=dist[-1]
    assert Fraction(sum(abs(v)>=abs(obs) for v in dist),64)==pv[j]
    checks.append([sum(abs(v)>=abs(obs) for v in dist)/64,min(1,2*min(sum(v>=obs for v in dist),sum(v<=obs for v in dist))/64),sum(abs(sum(t*s for t,s in zip(g,held[:,j])))>=abs(held[:,j].sum())-1e-10 for g in product([-1,1],repeat=6))/64])
a=pd.DataFrame(checks,columns=['absolute','doubled','fixed'],index=['A','B'])
for test in ['absolute','doubled','fixed']:
    a[test+'Holm']=np.minimum(1,np.maximum(a[test],a[test].min()*2))
a.to_csv(out/'sensitivity.csv')
print(a.to_string())
print(null.min(0),null.max(0),null.mean(0))
