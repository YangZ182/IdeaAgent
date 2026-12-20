from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
import pandas as pd,numpy as np
o=Path(__file__).resolve().parent
s=pd.read_csv(o/'summary.csv',index_col=0)
f=pd.read_csv(o/'folds.csv',index_col=0)
fresh=pd.read_csv(o/'fresh_check.csv')
p=pd.read_csv(o/'sensitivity.csv',index_col=0)
base=o.parent/'full_pool'
ink='#162f46'; blue='#47648a';green='#007767';rust='#ab4c29'
plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink})
for test,title in zip('AB',['Coverage of cross-domain design ideas','Transfer beyond the first recommendation']):
    old=pd.read_csv(base/f'{test}_Domain.csv',index_col=0).loc[f.index]
    assert np.allclose(s.loc['Held',test],(old.Off+f[test]).mean())
    fig,(ax,bx)=plt.subplots(1,2,figsize=(11.5,5.6),gridspec_kw={'width_ratios':[1.45,1]})
    fig.subplots_adjust(left=.105,right=.956,top=.715,bottom=.315,wspace=.38)
    fig.text(.028,.91,test+'   '+title,fontsize=17,weight='bold')
    fig.text(.028,.837,'Rank limit chosen on five teams, evaluated on the sixth    /    158 previous windows    /    Separate check on 15 new windows',fontsize=10.5)
    for i,(t,row) in enumerate(old.iterrows()):
        z=row.Off+f.loc[t,test]
        ax.plot([row.Off,z],[i,i],lw=2.5,c='#becbd2')
        ax.scatter(row.Off,i,c=blue,s=46,zorder=3)
        ax.scatter(z,i,c=green,s=46,marker='s',zorder=3)
        ax.text(z+.03,i,f'+{z-row.Off:.3f}',va='center',color=green)
    ax.set_xlim(0,1.04 if test=='A' else .9);ax.set_ylim(5.5,-.5)
    ax.set_yticks(range(6),[t+'   k='+str(int(f.loc[t,'limit'])) for t in f.index],fontsize=9)
    ax.set_title('No edges  ●    vs.    graph with rank limit  ■',loc='left',fontsize=11,weight='bold',pad=10)
    ax.set_xlabel('Distinct qualifying areas per window' if test=='A' else 'Qualifying cards in slots 2 and 3 per window')
    for j,col in enumerate([test,test+'_kept']):
        left=0
        for n,c in [(sum(fresh[col]<0),rust),(sum(fresh[col]==0),'#d6dfe5'),(sum(fresh[col]>0),green)]:
            bx.barh(j,n,left=left,height=.52,color=c)
            if n:bx.text(left+n/2,j,str(n),ha='center',va='center',weight='bold',color=ink if c.startswith('#d') else 'white')
            left+=n
        assert left==15
    bx.set_title('New windows: graph vs. off',loc='left',fontsize=11,weight='bold',pad=10)
    bx.set_yticks([0,1],['Unlimited','Limited']);bx.invert_yaxis();bx.set_xticks([])
    bx.set_xlabel('Loss   /   Tie   /   Win     (15 windows)')
    for a in (ax,bx):
        a.spines[:].set_visible(False);a.tick_params(length=0,pad=6)
    ax.set_axisbelow(True);ax.grid(axis='x',color='#e2eaef')
    fig.text(.028,.188,f'Previous mean   {s.loc["Off",test]:.3f} → {s.loc["Held",test]:.3f}     |     Joint-null refit, Holm p = {p.loc[test,"absoluteHolm"]:.5f}     |     Doubled-tail sensitivity, Holm p = {p.loc[test,"doubledHolm"]:.4f}',weight='bold',fontsize=10)
    fig.text(.028,.116,'New-window outcome: '+('breadth among the two suggestions after the shared anchor.' if test=='A' else 'blinded preference for the best cross-domain adaptation, not a card count.'),fontsize=9.5)
    fig.text(.028,.056,'Exploratory model ratings. A fallback repeats the no-edge panel and counts as a tie. The two samples use different scoring rules.',fontsize=9.5)
    for ext in ['pdf','png']:fig.savefig(o/f'{test}.{ext}',dpi=300)
    plt.close(fig)
    im=Image.open(o/f'{test}.png');im.thumbnail((800,415));im.save(o.parents[1]/'work'/f'limit{test}.png')
