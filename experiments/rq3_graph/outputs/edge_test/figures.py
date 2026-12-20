from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from itertools import combinations
from PIL import Image
out=Path(__file__).resolve().parent
ref=out.parent/'full_pool'
table=pd.read_csv(out/'tests.csv')
raw=pd.read_csv(ref/'scores.csv')
raw=raw[(raw.scale=='Domain')&(raw.subset=='Main')]
pvals=[]
for i,f in enumerate(['within','stratified']):
    d=np.load(out/(f+'.npy'))
    assert d.shape==(20000,2)
    for j,t in enumerate('AB'):
        n=(d[:,j].round(10)>=round(d[0,j],10)).sum()
        pvals.append(2*n/len(d))
        assert abs(d[0,j]-table.gain.iloc[2*i+j])<1e-10
assert np.allclose([max(len(block)*min(pvals[k] for k in block) for n in range(1,5) for block in combinations(range(4),n) if i in block) for i in range(4)],table.holm)
ink='#132e44';teal='#00766b';blue='#3e5d85';grey='#617384';red='#ab4127'
plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':ink,'xtick.color':grey,'ytick.color':ink,'axes.labelcolor':ink})
for j,t in enumerate('AB'):
    g=table[table.test==t].iloc[1]
    team=raw.pivot(index=['team','query'],columns='method',values=t).groupby(level=0).mean()
    assert np.allclose(team.Graph.mean()-team.Off.mean(),g.gain)
    delta=team.Graph-team.Off
    assert (delta>0).all()
    fig=plt.figure(figsize=(11.4,5.65))
    gs=fig.add_gridspec(2,2,left=.101,right=.965,bottom=.248,top=.735,wspace=.29,hspace=.5,width_ratios=[1,1.08])
    ax=fig.add_subplot(gs[:,0])
    title=['Distinct cross-domain ideas by design area','Cross-domain suggestions beyond the first card'][j]
    desc=['Number of qualifying design areas among the three cards','Number of qualifying cards in slots 2 and 3 outside the first card’s design area'][j]
    fig.text(.027,.914,t+'    '+title,fontsize=17,weight='bold')
    fig.text(.027,.852,desc+'   /   158 windows, 6 teams',fontsize=11)
    ax.set_title('Original graph versus no edges',loc='left',weight='bold',pad=12,fontsize=11)
    for i,(name,row) in enumerate(team.iterrows()):
        ax.plot([row.Off,row.Graph],[i,i],lw=2.4,color='#b6c4ce')
        ax.scatter(row.Off,i,color=blue,s=44,zorder=4)
        ax.scatter(row.Graph,i,color=teal,s=48,zorder=4)
        ax.text(row.Graph+.032,i,f'+{row.Graph-row.Off:.3f}',va='center',fontsize=9,color=teal)
    ax.set_yticks(range(6),team.index);ax.set_ylim(5.55,-.55)
    ax.set_xlim(0,1.01);ax.set_xlabel('Mean per window',labelpad=5)
    for i,f in enumerate(['within','stratified']):
        bx=fig.add_subplot(gs[i,1])
        vals=np.load(out/(f+'.npy'))[1:,j]
        bins=np.arange(-.201,.252,.005)
        assert vals.min()>bins.min() and vals.max()<bins.max()
        bx.hist(vals,bins=bins,color=['#92acc2','#527ea1'][i],weights=np.ones(len(vals))/len(vals))
        bx.axvline(0,color=grey,lw=.7,ls=':')
        bx.axvline(g.gain,color=red,lw=2)
        bx.set_title(['Shuffle within source meeting','Shuffle within meeting and rank group'][i],loc='left',fontsize=10.5,weight='bold',pad=7)
        bx.set_xlim(-.18,.24);bx.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        bx.text(.985,.86,'p = %.4f'%table[table.test==t].holm.iloc[i],ha='right',transform=bx.transAxes,fontsize=9,backgroundcolor='white')
        if i:bx.set_xlabel('Gain over no edges   /   red line = observed gain',labelpad=5)
    for axis in fig.axes:
        axis.spines[:].set_visible(False);axis.set_axisbelow(True);axis.grid(axis='x',color='#e9edf0')
        axis.tick_params(length=0,pad=5)
    fig.text(.027,.118,f'Team means   {g.off:.3f} → {g.on:.3f}   (+{100*g.gain/g.off:.1f}%)     |     Paired graph vs. off: raw p = .03125, Holm p = .25 across eight comparisons.',weight='bold',fontsize=10)
    fig.text(.027,.066,'Right panels test card placement, with 19,999 permutations per scheme and Holm correction across four tests. Bars show the fraction per bin.',fontsize=9)
    fig.text(.027,.025,'Exploratory replay. Qualifying cards have model scores I ≥ 2 and R < 2 and come from outside the detected discussion areas.',fontsize=9)
    for ext in ['png','pdf']:fig.savefig(out/f'{t}.{ext}',dpi=320)
    plt.close(fig)
    im=Image.open(out/f'{t}.png');im.thumbnail((850,440));im.save(out.parents[1]/'work'/f'edge{t}.png')
