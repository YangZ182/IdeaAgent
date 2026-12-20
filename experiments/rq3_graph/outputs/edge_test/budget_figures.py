from pathlib import Path
import pandas as pd, numpy as np, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
out=Path(__file__).resolve().parent
x=pd.read_csv(out/'matched_windows.csv')
r=pd.read_csv(out/'matched.csv')
blue='#395a7c';teal='#027568';orange='#a8442c';ink='#17344a'
plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'axes.labelcolor':ink})
for test,name in zip('AB',['Breadth of transferable design areas','Transferable suggestions after the first card']):
    fig,axes=plt.subplots(1,2,figsize=(11,5.4))
    fig.subplots_adjust(left=.102,right=.97,bottom=.265,top=.72,wspace=.29)
    fig.text(.027,.91,test+'    '+name,fontsize=17,weight='bold')
    fig.text(.027,.845,'Original graph versus a graph-free random selection   /   158 windows, 6 teams   /   Fixed first card and three-card budget',fontsize=10.5)
    for ax,j in zip(axes,[False,True]):
        t=x[x.tight==j].groupby('team')[[test,'expected'+test]].mean()
        z=r[(r.test==test)&(r.tight==j)].iloc[0]
        assert np.allclose([z.on,z.off],t.mean().values)
        for i,(team,(on,off)) in enumerate(t.iterrows()):
            ax.plot([off,on],[i,i],lw=2.5,color='#ced7da')
            ax.scatter(off,i-.066,color=blue,s=40,zorder=4,marker='o')
            ax.scatter(on,i+.066,color=teal,s=45,zorder=4,marker='s')
            ax.text(max(on,off)+.03,i,f'{on-off:+.3f}',va='center',color=ink if on>=off else orange,fontsize=9)
        ax.set_title(['Match replacement count','Also match total rank'][j],loc='left',fontsize=12,weight='bold',pad=11)
        ax.set_yticks(range(6),t.index);ax.set_ylim(5.55,-.55);ax.set_xlim(0,1.04 if test=='A' else .91)
        ax.set_xlabel(f'Baseline {z.off:.3f}   →   Graph {z.on:.3f}      |      Δ {z["diff"]:+.3f}',labelpad=7)
        ax.spines[:].set_visible(False);ax.grid(axis='x',color='#e4eaef');ax.set_axisbelow(True);ax.tick_params(length=0,pad=5)
        ax.text(.0,-.32,f'Random-policy tail, adjusted {z.twoTailHolm:.4f}   /   Team p, adjusted {z.teamPHolm:.3f}',transform=ax.transAxes,fontsize=9,weight='bold')
    fig.text(.1,.79,'●   Graph-free expectation',color=blue,fontsize=10)
    fig.text(.34,.79,'■   Original graph',color=teal,fontsize=10)
    fig.text(.027,.035,'Only the random policy is resampled. Team inference uses six paired differences. Each family has four Holm-adjusted comparisons.',fontsize=9)
    for ext in ['pdf','png']:fig.savefig(out/f'budget_{test}.{ext}',dpi=310)
    plt.close(fig)
    im=Image.open(out/f'budget_{test}.png');im.thumbnail((800,410));im.save(out.parents[1]/'work'/f'budget{test}.png')
