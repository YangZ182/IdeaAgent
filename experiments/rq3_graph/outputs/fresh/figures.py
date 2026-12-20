from score import *
from scipy.stats import binomtest
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from collections import Counter
plt.rcParams.update({'pdf.fonttype':42,'font.size':10,'text.color':'#1a3247','xtick.color':'#425568','ytick.color':'#1a3247'})
teal='#02756c';navy='#435f83';gray='#b0becb'
assert len(d)==15 and len(list((out/'blind').glob('*.json')))==15
assert abs(binomtest(5,9).pvalue-s.iloc[1].p)<1e-12
for test in 'AB':
    count=Counter({0:1})
    for y in d[test]:
        tmp=Counter()
        for key,val in count.items():
            tmp[key-y]+=val;tmp[key+y]+=val
        count=tmp
    assert sum(v for k,v in count.items() if abs(k)>=abs(d[test].sum()))/2**len(d)==s[s.test==test].p.iloc[0]
    fig,(ax,bx)=plt.subplots(1,2,figsize=(10.6,4.9),gridspec_kw={'width_ratios':[1.55,1]})
    fig.subplots_adjust(left=.102,right=.95,top=.725,bottom=.256,wspace=.35)
    title='Breadth of cross-domain suggestions' if test=='A' else 'Which panel offered the better adaptation?'
    fig.text(.031,.909,test+'    '+title,fontsize=17,weight='bold')
    fig.text(.031,.838,'15 previously unscored windows with different recommendation sets    /    5 teams    /    blinded model ratings',fontsize=10.5)
    if test=='A':
        for i,(team,row) in enumerate(tm.iterrows()):
            ax.plot([row.off,row.on],[i,i],color=gray,lw=2)
            ax.scatter(row.off,i-.07,c=navy,s=57,zorder=3)
            ax.scatter(row.on,i+.07,c=teal,s=55,marker='s',zorder=3)
            ax.text(max(row.off,row.on)+.065,i,f'{row.A:+.2f}',va='center',fontsize=9)
        ax.set_xlim(-.1,1.73);ax.set_ylim(4.5,-.5)
        ax.set_xlabel('Mean qualifying domains in the two suggestions')
        ax.set_title('No edges  ●    vs.    graph  ■',weight='bold',loc='left',fontsize=11)
        u=[d.off.mean(),d.on.mean()]
        bx.bar(['No edges','Graph'],u,color=[navy,teal],width=.58)
        for i,v in enumerate(u):bx.text(i,v+.03,f'{v:.2f}',ha='center',weight='bold')
        bx.set_ylim(0,1);bx.set_title('All selected windows',weight='bold',loc='left',fontsize=11)
        note='Graph higher in 6 windows, tied in 7 and lower in 2. Holm-adjusted p = .469 by window and 1.00 by team.'
    else:
        for axis,dat in [(ax,[g.B for _,g in d.groupby('team')]),(bx,[d.rawB,d.B])]:
            for i,z in enumerate(dat):
                left=0
                for value,color in [(-1,navy),(0,gray),(1,teal)]:
                    n=sum(z==value)
                    if n:
                        axis.barh(i,n,left=left,color=color,height=.56)
                        axis.text(left+n/2,i,str(n),ha='center',va='center',color='white' if value else '#19344b',weight='bold')
                    left+=n
            axis.invert_yaxis();axis.set_xticks([])
        ax.set_title('Checked preferences by team',loc='left',weight='bold',fontsize=11)
        bx.set_yticks([0,1],['Raw','Checked'])
        bx.set_title('All 15 decisions',loc='left',fontsize=11,weight='bold')
        for j,(lab,c) in enumerate([('No edges',navy),('Tie',gray),('Graph',teal)]):
            fig.text(.105+j*.132,.194,'■  '+lab,color=c if j!=1 else '#708494',weight='bold')
        note='Three raw choices did not pass the evidence rule and became ties. Holm-adjusted p = 1.00 by window and by team.'
    ax.set_yticks(range(5),tm.index)
    for axis in [ax,bx]:
        axis.spines[:].set_visible(False);axis.tick_params(length=0,pad=6);axis.set_axisbelow(True)
        if test=='A':axis.grid(axis='y' if axis==bx else 'x',color='#e5ebef')
    fig.text(.031,.10,note,fontsize=10,weight='bold')
    fig.text(.031,.041,'Both panels share the first card. Windows were selected for disagreement. These results do not estimate effects across all meetings.',fontsize=9)
    for ext in ['png','pdf']:fig.savefig(out/f'{test}.{ext}',dpi=320)
    plt.close(fig)
    im=Image.open(out/f'{test}.png');im.thumbnail((770,390));im.save(out.parents[1]/'work'/f'fresh{test}.png')
