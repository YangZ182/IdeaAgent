from pathlib import Path
from collections import Counter,defaultdict
from itertools import product
import json,numpy as np,pandas as pd
p=Path(__file__).resolve().parents[2]/'artifacts/runs/rq3'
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
import re
patterns={
'B':'buttons?|keys?|keypads?|joysticks?|scroll|wheels?|sliders?|switches?|press|push|layout',
'F':'find|finding|finder|lost|lose|locate|locator|beep|beeping|misplace',
'P':'power|batteries|battery|charging|charge|charger|rechargeable|kinetic|energy|solar',
'S':'shape|shaped|colour|colours|color|colors|plastic|rubber|material|materials|case|casing|ergonomic|ergonomics|grip|shell|curved|housing',
'N':'screen|screens|menus?|lcd|navigation|navigate|display|channels?|scrolling',
'V':'voice|speech|recognition|microphone|vocabulary|spoken',
'C':'infrared|wireless|signal|receiver|transmitter|chip|chips|bluetooth|connection',
'L':'child|children|lock|locking|locked|parental',
'M':'macro|macros|programmable|programming|universal',
'H':'instructions|manual|feedback|help|indicator|labels?|icons?',
'E':'ambient|lighting|backlight|lights'}
audit=[]; orders={}; dom={}
for q,z in sorted(b.items()):
    team=q[:6]
    ids,adj=graphs[q[:7]]
    txt=z['query']['query_text'].lower()
    hits={k:re.findall(r'\b(?:'+pat+r')\b',txt) for k,pat in patterns.items()}
    domains={k for k,w in hits.items() if len(w)>=2}
    bm=z['bm25']+sorted(ids-set(z['bm25']))
    vr=v[q]['methods']['vector']['selected_ids']
    assert set(bm)==set(vr)==ids==set(d[d['query']==q].card)
    base=sorted(bm,key=lambda x:-((1/(2+bm.index(x)) if x in z['bm25'] else 0)+1/(2+vr.index(x))))
    orders[q]=base; dom[q]=domains
    audit.append([q,''.join(sorted(domains)),json.dumps({k:w for k,w in hits.items() if w}),txt])

from sklearn.feature_extraction.text import TfidfVectorizer
from itertools import combinations
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
old=pd.read_csv(out.parent/'controlled/choices.csv',keep_default_na=False)
coarse={t:group for group,letters in [('Interaction','BNVMH'),('Electronics','CPE'),('Form','S'),('Safety','LF')] for t in letters}
results=[]; slates=[]
for m,(ids,adj) in graphs.items():
    g=read(f'graph_snapshots/{m[:6]}/{chr(ord(m[-1])-1)}.json')
    docs={c['card_id']:c['title']+' '+c['description'] for c in g['cards']}
    ids=sorted(ids)
    X=TfidfVectorizer(analyzer='char',ngram_range=(2,4)).fit_transform([docs[i] for i in ids])
    sim=(X@X.T).toarray()
    pairs=list(combinations(range(len(ids)),2))
    real={frozenset((ids[i],ids[j])) for i,j in pairs if ids[i] in adj[ids[j]]}
    text={frozenset((ids[i],ids[j])) for i,j in sorted(pairs,key=lambda ij:-sim[ij])[:len(real)]}
    assert len(real)==len(text)
    for q,order in orders.items():
        if q[:7]!=m or not dom[q]:continue
        for method,links in [('Off',set()),('Text',text),('Graph',real)]:
            sel=[]
            for j in range(3):
                sel.append(min((c for c in order if c not in sel),key=lambda c:sum(frozenset((c,h)) in links for h in sel)))
            if method!='Text':
                name='Original' if method=='Graph' else 'None'
                assert sel==old[(old.q==q)&(old.kind==name)].card.tolist()
            slates.append([q,method,len(ids),len(links),*sel])
            for scale,category in [('Topic',lambda c:c),('Domain',coarse.get)]:
                exclude={category(c) for c in dom[q]}
                for subset,score,rel,threshold in [('Main','I','R',2),('Strict','I','R',3),('Repeat','I2','R2',2)]:
                    if pd.isna(labels[q,sel[0]][score]):continue
                    valid=[category(topic[c]) for c in sel if category(topic[c]) not in exclude and labels[q,c][score]>=threshold and labels[q,c][rel]<2]
                    results.append([q[:6],q,method,scale,subset,len(set(valid)),sum(c!=category(topic[sel[0]]) for c in valid)])
pd.DataFrame(slates,columns=['query','method','pool','edges','first','second','third']).to_csv(out/'slates.csv',index=False)
r=pd.DataFrame(results,columns=['team','query','method','scale','subset','A','B'])
r.to_csv(out/'scores.csv',index=False)
sign=np.array(list(product([-1,1],repeat=6)))
summary=[]
for (scale,subset),block in r.groupby(['scale','subset']):
    for test in 'AB':
        t=block.pivot(index=['team','query'],columns='method',values=test)
        tm=t.groupby(level=0).mean()
        for control in ['Off','Text']:
            z=tm.Graph-tm[control]
            w=t.Graph-t[control]
            loo=(z.sum()-z)/5
            pv=np.mean(abs(sign@z.to_numpy())>=abs(z.sum())-1e-10)
            summary.append([scale,subset,test,control,len(w),tm[control].mean(),tm.Graph.mean(),z.mean(),sum(z>0),sum(w>0),sum(w<0),loo.min(),loo.max(),pv])
s=pd.DataFrame(summary,columns='scale subset test control n base graph diff teams wins losses lo hi p'.split())
for key,idx in s.groupby('subset').groups.items():
    a=s.loc[idx].sort_values('p')
    s.loc[a.index,'holm']=np.minimum(1,np.maximum.accumulate(a.p.to_numpy()*np.arange(8,0,-1)))
s.to_csv(out/'summary.csv',index=False)
print(s[s.subset=='Main'].round(4).to_string(index=False))
print(s[(s.subset!='Main')&(s.control=='Off')].round(4).to_string(index=False))

plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':'#152f47','axes.labelcolor':'#152f47','xtick.color':'#45576b','ytick.color':'#152f47'})
for test,title in [('A','Distinct domains in three recommendations'),('B','New directions beyond the first recommendation')]:
    fig,axes=plt.subplots(1,2,figsize=(10,4.95))
    fig.subplots_adjust(left=.108,right=.965,wspace=.32,top=.72,bottom=.245)
    fig.text(.028,.91,test+'    '+title,fontsize=17,weight='bold')
    fig.text(.028,.836,'Complete candidate pools   /   158 windows   /   I ≥ 2 and R < 2   /   Outside the detected discussion categories',fontsize=10.5)
    for ax,scale in zip(axes,['Domain','Topic']):
        z=r[(r.scale==scale)&(r.subset=='Main')].groupby(['team','method'])[test].mean().unstack()
        z.loc['Mean']=z.mean()
        z.to_csv(out/f'{test}_{scale}.csv')
        for j,(team,row) in enumerate(z.iterrows()):
            ax.plot([row.min(),row.max()],[j,j],color='#bcc8d0',lw=1.6)
        for i,(method,label,col,mk) in enumerate([('Off','No edges','#344868','o'),('Text','Text similarity','#c07416','^'),('Graph','Original graph','#007566','s')]):
            ax.scatter(z[method],np.arange(7)+(i-1)*.16,c=col,label=label,marker=mk,s=36,zorder=3)
        ax.set_yticks(range(7),z.index)
        ax.set_ylim(6.55,-.55);ax.set_xlim(0,1.48 if test=='A' else 1.32)
        ax.axhspan(5.58,6.55,color='#eef4f4',zorder=-2)
        ax.set_title('Four design domains' if scale=='Domain' else 'Eleven design topics',loc='left',weight='bold',fontsize=11)
        ax.spines[:].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='x',color='#e5ebee')
        ax.tick_params(length=0,pad=5)
        ax.set_xlabel('Mean qualifying '+('categories' if test=='A' else 'cards')+' per window')
    axes[0].legend(loc='lower left',bbox_to_anchor=(0,1.107),ncol=3,frameon=False,borderaxespad=0,handletextpad=.3)
    fig.text(.028,.068,'Graph vs. no edges: six positive team differences in both panels. Two-sided p = .03125, Holm p = .25 across eight comparisons.',fontsize=9)
    fig.text(.028,.022,'Graph vs. text similarity: neither panel reaches significance. The same queries and model ratings underlie both panels.',fontsize=9)
    for suffix in ['pdf','png']:fig.savefig(out/f'full_{test}.{suffix}',dpi=320)
    plt.close(fig)


