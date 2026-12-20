from pathlib import Path
from itertools import product
import numpy as np,pandas as pd,json
out=Path(__file__).resolve().parent
read=lambda f:json.loads((out/f).read_text(encoding='utf8'))
rows=[]; audit=[]
clean=lambda s:''.join(s.split())
for q in read('sample.json'):
    r=read('blind/'+q['qid']+'.json')
    body=json.loads(r['payload']['messages'][1]['content'])
    result=json.loads(r['response']['choices'][0]['message']['content'])
    assert body['current']==q['discussion'] and set(body['left']+body['right'])<={c['id'] for c in result['ratings']}<=set(body['cards'])
    assert len({c['id'] for c in result['ratings']})==len(result['ratings'])
    assert result['winner'] in ['left','right','tie']
    ok={}
    for c in result['ratings']:
        i=c['id']
        assert c['grade'] in range(4)
        ev=bool(clean(c['quote']) and clean(c['quote']) in clean(body['cards'][i]))
        good=ev and c['source']!=result['domain'] and c['source'] in list('USEFM') and result['domain'] in list('USEFM') and bool(c['application'].strip()) and c['grade']>=2
        if good:ok[i]=c['source']
        audit.append(dict(q=q['qid'],goal=result['goal'],domain=result['domain'],card=body['cards'][i],validQuote=ev,good=good,**c))
    sets=[set(body[k])&ok.keys() for k in ['left','right']]
    A=[len({ok[i] for i in z}) for z in sets]
    win={'left':1,'right':-1,'tie':0}[result['winner']]
    fixed=win if sets[0]!=sets[1] and sets[int(win<0)] else 0
    sign=1 if q['left']=='on' else -1
    rows.append(dict(team=q['team'],q=q['qid'],on=A[int(sign<0)],off=A[int(sign>0)],A=sign*(A[0]-A[1]),B=sign*fixed,rawB=sign*win,reason=result['reason'],tokens=r['response']['usage']['total_tokens']))
a=pd.DataFrame(audit)
d=pd.DataFrame(rows)
print(d.drop(columns='reason').to_string(index=False))
print('pairs',len(a),'failed quote',len(a[(a.grade>=2)&~a.validQuote]),'total',d.tokens.sum())
d.to_csv(out/'results.csv',index=False,encoding='utf-8-sig')
a.to_csv(out/'judgments.csv',index=False,encoding='utf-8-sig')
def stats(df,name):
    signs=np.array(list(product([-1,1],repeat=len(df))))
    y=df[['A','B']].to_numpy()
    p=(abs(signs@y)>=abs(y.sum(axis=0))-1e-10).mean(axis=0)
    return pd.DataFrame({'unit':name,'test':['A','B'],'n':len(y),'delta':y.mean(0),'wins':(y>0).sum(0),'ties':(y==0).sum(0),'losses':(y<0).sum(0),'p':p,'holm':np.minimum(1,np.maximum(2*p.min(),p))})
tm=d.groupby('team')[['A','B','on','off']].mean()
s=pd.concat([stats(d,'window'),stats(tm,'team')])
print(tm);print(s);print(d[['on','off']].mean())
s.to_csv(out/'tests.csv',index=False)
