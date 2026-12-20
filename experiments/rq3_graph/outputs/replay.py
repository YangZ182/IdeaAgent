from pathlib import Path
from collections import Counter,defaultdict
from itertools import product
import json,numpy as np,pandas as pd
p=Path(__file__).resolve().parents[1]/'artifacts/runs/rq3'
out=Path(__file__).resolve().parent
read=lambda f: json.loads((p/f).read_text(encoding='utf8'))
b=read('bm25_graph/rankings.json')
v=read('six_team_v3/retrieval/rankings.json')
d=pd.read_csv(p/'six_team_v3/labels_joined.csv')
rep=pd.read_csv(p/'six_team_v3/repeat_paired_scores.csv')
d=d.merge(rep[['query','card','I2','R2']].rename(columns={'card':'anonymous_card'}),how='left',validate='1:1',on=['query','anonymous_card'])
assert len(b)==200 and len(d)==1927 and d.I2.count()==481
# B buttons, F finding, P power, S shell, N navigation/display, V voice,
# C connectivity, L lock, M macros, H help/feedback, E ambient
# 0 generic goal or cosmetic, 1 specified feature, 2 concrete action-effect or combination
codes={
'ES2003':'S1 M2 B1 B2 M2 N2 N1 F2 S0 F1 N2 N2 S2 M1 S2 S0 C2 N2',
'ES2007':'B2 B1 L1 C1 L2 F1 B0 B1 B1 S0 P2',
'ES2008':'B1 F0 B1 C0 P1 B1 B2 B2 F2 P2 S1 S1 P1 S1 N2',
'ES2014':'B0 F1 H0 B2 B2 F2 B2 F2 P1 B2 B1 S1',
'IS1007':'N2 V2 N2 E2 C1 P2 N2 V2 C0 P1 S1 V1 F2 N2 H2 L1 V2 N2 V2',
'TS3010':'B1 H2 F2 P1 S1 F2 H2 N1 N2 S1 S2 B2 N1 N2'}
topic={}; quality={}; titles={}; graphs={}
for team,line in codes.items():
    for c,s in zip(read(f'graph_snapshots/{team}/c.json')['cards'],line.split(),strict=True):
        x=c['card_id']
        topic[x],quality[x],titles[x]=s[0],int(s[1]),c['title']
    for stage,prev in zip('bcd','abc'):
        g=read(f'graph_snapshots/{team}/{prev}.json')
        ids={c['card_id'] for c in g['cards']}
        assert all(c['meeting_id']<team+stage and titles[c['card_id']]==c['title'] for c in g['cards'])
        adj=defaultdict(set)
        for e in g['edges']:
            x,y=e['source_id'],e['target_id']
            assert {x,y}<=ids
            adj[x].add(y);adj[y].add(x)
        graphs[team+stage]=ids,adj
labels=d.set_index(['query','card']).to_dict('index')
rows=[]
for m,(ids,adj) in graphs.items():
    seen=defaultdict(Counter)
    for q in sorted(k for k in b if k.startswith(m)):
        raw=b[q]['bm25']
        bm=raw+sorted(ids-set(raw))
        vr=v[q]['methods']['vector']['selected_ids']
        assert set(bm)==set(vr)==ids==set(d[d['query']==q].card)
        base={x:(1/(2+raw.index(x)) if x in raw else 0)+1/(2+vr.index(x)) for x in ids}
        for k in [1,3]:
            methods={'BM25':bm,'BM25raw':raw,'Vector':vr,'PPR':list(dict.fromkeys(b[q]['graph']['selected_ids']+bm)),'VectorPPR':list(dict.fromkeys(v[q]['methods']['ideaagent']['selected_ids']+vr)),'Fusion':sorted(bm,key=base.get,reverse=True)}
            for name in ['LocalEdges','BareEdges','RotateEdges','Prior','Topics','Edges','Graph','Rotate','RotatePrior','RotateGraph','RotateTopics']:
                chosen=[]
                hist=seen[k,name]
                def score(x):
                    penalty=0
                    if name in ['Topics','Graph','RotateGraph','RotateTopics']:
                        penalty+=sum(topic[x]==topic[y] for y in chosen)
                    if name in ['LocalEdges','BareEdges','RotateEdges','Edges','Graph','RotateGraph']:
                        penalty+=0.5*len(adj[x].intersection(chosen))
                        if name!="LocalEdges": penalty+=0.25*sum(hist[y] for y in adj[x])/max(1,len(adj[x]))
                    return base[x]+(0 if name in ['LocalEdges','Rotate','BareEdges','RotateEdges'] else .5*quality[x])-penalty-(2*hist[x] if name.startswith('Rotate') else 0)
                while len(chosen)<min(k,len(ids)):
                    chosen.append(max((x for x in bm if x not in chosen),key=score))
                methods[name]=chosen
            for name,r in methods.items():
                assert len(set(r[:k]))==min(k,len(r))
                for j,x in enumerate(r[:k]):
                    z=labels[q,x]
                    rows.append(dict(team=m[:-1],meeting=m,query=q,k=k,method=name,rank=j+1,card=x,title=titles[x],topic=topic[x],prior=quality[x],**{a:z[a] for a in ['I','R','I2','R2']}))
                seen[k,name].update(r[:k])
r=pd.DataFrame(rows)
assert r[r.method!='BM25raw'].groupby(['method','k','query']).size().reset_index(name='n').eval('n==k').all()

def metrics(r):
    i=r[r.I>=2]
    a=i[i.R<2]
    h=r[r.I==3]
    return pd.Series(dict(breadth=i.groupby('query').topic.nunique().sum()/r['query'].nunique(),assoc=a.groupby('query').topic.nunique().sum()/r['query'].nunique(),strong=len(h)/len(r),strongUnique=h.groupby("meeting").card.nunique().sum()/r.meeting.nunique(),unique=i.groupby('meeting').card.nunique().sum()/r.meeting.nunique(),ua=a.groupby('meeting').card.nunique().sum()/r.meeting.nunique(),rate=len(i)/len(r)))
s=r.groupby(['k','method','team'])[['query','meeting','topic','card','I','R']].apply(metrics)

r.to_csv(out/'displays.csv',index=False,encoding='utf-8-sig')
s.to_csv(out/'teams.csv')
rr=r[r.I2.notna()].copy()
rr['I'],rr['R']=rr.I2,rr.R2
sr=rr.groupby(['k','method','team'])[['query','meeting','topic','card','I','R']].apply(metrics)
sr.to_csv(out/'repeat.csv')
sign=np.array(list(product([-1,1],repeat=6)))
tests=[]
for k,name in [(3,'Graph'),(1,'RotateGraph')]:
    for col in s.columns:
        t=s.loc[k][col].unstack(0)
        for other in t:
            diff=(t[name]-t[other]).to_numpy()
            pv=np.mean(abs(sign@diff)>=abs(diff.sum())-1e-10)
            tests.append([k,col,name,other,t[name].mean(),t[other].mean(),diff.mean(),(diff>0).sum(),pv])
tab=pd.DataFrame(tests,columns=['k','metric','model','control','mean','baseline','diff','wins','p_two'])
tab.to_csv(out/'tests.csv',index=False)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':'#17344a','axes.labelcolor':'#17344a','xtick.color':'#526879','ytick.color':'#17344a'})
for k,col,model,controls,labels,stem,title,unit in [
 (3,'breadth','Graph',['BM25','Vector','PPR','Fusion','Prior','BareEdges','Topics','Graph'],['BM25','Vector','BM25 + PPR','Rank fusion','Fusion + prior','Fusion + edges','Prior + topics','Full graph'],'window','How many design topics appear in three suggestions?','Distinct topics with I ≥ 2 per window'),
 (1,'unique','RotateGraph',['BM25','Vector','PPR','Fusion','Rotate','RotatePrior','RotateEdges','RotateGraph'],['BM25','Vector','BM25 + PPR','Rank fusion','Rotation','Rotation + prior','Rotation + edges','Full graph + rotation'],'meeting','How many different ideas surface over a meeting?','Distinct cards with I ≥ 2 per meeting')]:
    t=s.loc[k][col].unstack(0)
    fig,(ax,bx)=plt.subplots(1,2,figsize=(11,4.9),gridspec_kw={'width_ratios':[1,1.05]})
    fig.subplots_adjust(left=.19,right=.96,bottom=.24,top=.75,wspace=.38)
    fig.text(.035,.91,title,fontsize=17,weight='bold')
    fig.text(.035,.83,unit+'   /   '+('3 cards per window' if k==3 else '1 card per window')+'   /   200 windows across 18 follow-up meetings',fontsize=11)
    teal='#00796e'; grey='#879caf'
    for j,n in enumerate(controls):
        val=t[n].mean()
        ax.barh(j,val,color=teal if n==model else '#45647b' if j==0 else '#b6c7d2',height=.62)
        ax.text(val+.02*t[model].mean(),j,f'{val:.2f}',va='center',fontsize=10)
    ax.set_yticks(range(len(labels)),labels);ax.invert_yaxis()
    ax.set_xlim(0,t[model].mean()*1.22)
    for j,(team,row) in enumerate(t.iterrows()):
        a,z=row.BM25,row[model]
        bx.plot([a,z],[j,j],color='#b7c8d1',lw=2)
        bx.scatter([a,z],[j,j],c=['#45647b',teal],s=56,zorder=3)
        bx.text(z+.025*t[model].max(),j,f'+{z-a:.2f}',va='center',color=teal,fontsize=9)
    bx.set_yticks(range(6),t.index);bx.set_ylim(5.5,-.5)
    bx.set_xlim(t.BM25.min()*.85,t[model].max()*1.17)
    for axis,caption in [(ax,'Team macro-average'),(bx,'BM25  →  '+labels[-1]+' by team')]:
        axis.spines[:].set_visible(False);axis.tick_params(length=0,pad=6)
        axis.grid(axis='x',color='#e4ebef');axis.set_axisbelow(True)
        axis.set_title(caption,loc='left',weight='bold',fontsize=11,pad=9)
    fig.text(.035,.093,'Six of six teams improved over BM25. Two-sided exact sign-flip p = 0.03125 (unadjusted).',fontsize=10,weight='bold')
    fig.text(.035,.036,'Exploratory replay with model ratings. '+('Topic labels guide selection and scoring. Removing original edges yields 1.86.' if k==3 else 'Rotation with the same prior and no graph edges yields 5.00.'),fontsize=9)
    for ext in ['png','pdf']:fig.savefig(out/f'{stem}.{ext}',dpi=260)
    plt.close(fig)
print(s.loc[3].breadth.unstack(0)[['LocalEdges','Fusion']])

