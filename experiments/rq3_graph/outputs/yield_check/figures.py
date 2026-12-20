from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
o=Path(__file__).resolve().parent
ink='#112e44';navy='#3b5f86';teal='#007568';orange='#b45429'
plt.rcParams.update({'font.size':10,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'axes.labelcolor':ink,'pdf.fonttype':42})
def figstart(title,sub):
    fig,(a,b)=plt.subplots(1,2,figsize=(11.3,5.4))
    fig.subplots_adjust(left=.1,right=.967,bottom=.253,top=.71,wspace=.32)
    fig.text(.027,.91,title,fontsize=17,weight='bold')
    fig.text(.027,.836,sub,fontsize=11)
    for ax in [a,b]:
        ax.spines[:].set_visible(False);ax.tick_params(length=0,pad=6);ax.set_axisbelow(True);ax.grid(axis='x',color='#dfe6e8')
    return fig,a,b
def save(fig,t,caption,note):
    fig.text(.027,.101,caption,fontsize=10,weight='bold')
    fig.text(.027,.041,note,fontsize=9)
    for ext in ['pdf','png']:fig.savefig(o/f'{t}.{ext}',dpi=310)
    plt.close(fig)
    im=Image.open(o/f'{t}.png');im.thumbnail((810,402));im.save(o.parents[1]/'work'/f'ycheck{t}.png')
s=pd.read_csv(o/'summary.csv',index_col=0)
parts=pd.read_csv(o/'components.csv').query("outcome=='hit'").set_index('team')
assert np.isclose(s.loc['Graph','hit']-s.loc['Off','hit'],parts.total.mean())
parts.loc['Mean']=parts.mean(numeric_only=True)
fig,a,b=figstart('A    What accounts for the gain in cross-domain suggestions?','Two suggestions after a shared first card    /    158 windows    /    6 teams    /    Model-rated inspiration ≥ 2')
a.set_title('Change in hits per window',loc='left',weight='bold',fontsize=11)
for i,k,c in [(0,'exposure',navy),(1,'quality',teal)]:
    a.barh(np.arange(len(parts))+(i-.5)*.34,parts[k],height=.29,color=c,label=['Exposure','Hit rate'][i])
a.axvline(0,color=ink,lw=.7);a.set_yticks(range(7),parts.index);a.invert_yaxis()
a.set_xlabel('Contribution to graph − no edges')
a.legend(loc='lower left',bbox_to_anchor=(.37,1.09),frameon=False,ncol=2,handlelength=1.2,columnspacing=1)
b.set_title('Mean cross-domain hits per window',loc='left',fontsize=11,weight='bold')
for i,m in enumerate(['Off','Graph','Text','Rule']):
    val=s.loc[m,'hit']
    b.barh(i,val,color=[navy,teal,'#8da2b6','#8da2b6'][i],height=.56)
    b.text(val+.02,i,f'{val:.3f}',va='center')
b.set_yticks(range(4),['No edges','Original graph','Text similarity','Domain first'])
b.invert_yaxis();b.set_xlim(0,1.25);b.set_xlabel('Team macro-average')
save(fig,'A','Of the gain of 0.147 hits per window, 0.115 came from exposure and 0.032 from the hit-rate component.','Descriptive decomposition. The domain-first rule uses the same category labels as the outcome. Graph vs. no edges: Holm p = .219.')
z=pd.read_csv(o/'within_team.csv').set_index(['team','edges'])
fig,a,b=figstart('B    Does the graph select better cards within the same domains?','Identical first card, candidate pool and domain sequence    /    Graph edges changed 53 of 158 recommendation sets')
for ax,k,title in [(a,'hit','Inspiration ≥ 2'),(b,'top','Highest rating only (3)')]:
    w=z[k].unstack()
    ax.set_title(title+f'     {w[0].mean():.3f}  →  {w[1].mean():.3f}',fontsize=11,weight='bold',loc='left')
    for i,(team,row) in enumerate(w.iterrows()):
        ax.plot([row[0],row[1]],[i-.07,i+.07],lw=2,c='#b2c2c9')
        ax.scatter(row[0],i-.07,s=43,c=navy,zorder=3)
        ax.scatter(row[1],i+.07,s=46,c=teal,marker='s',zorder=3)
        delta=row[1]-row[0]
        ax.text(max(row)+(.03 if k=='hit' else .007),i,f'{delta:+.3f}' if delta else '0',va='center',color=orange if delta<0 else ink,fontsize=9)
    ax.set_yticks(range(6),w.index);ax.set_ylim(5.55,-.55);ax.set_xlim((.55,1.54) if k=='hit' else (0,.213))
    ax.set_xlabel('Mean cross-domain hits per window')
fig.text(.615,.773,'●  No edges',color=navy,weight='bold');fig.text(.756,.773,'■  Original graph',color=teal,weight='bold')
save(fig,'B','No clear within-domain gain. Both paired tests have Holm-adjusted p = 1.00.','The domain-first rule sets the two categories before ranking. Values next to points are paired differences. Ratings are model estimates.')

