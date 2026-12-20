"""Draw publication-style evidence figures from program outputs and saved counts."""
import sys,json,math,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager, colors as mcolors

ROOT=Path(__file__).resolve().parents[3]
PROJ=Path(__file__).resolve().parent
IM=PROJ/'images';IM.mkdir(exist_ok=True)
EV=PROJ/'evaluation'
TEXT='#314250'; MUTED='#697887'; AXIS='#B9C5CF'
B='#7895B2';M='#C8D0D8';T='#8FAEAA';G='#CDB98F';R='#C89A92';L='#E8EDF1'
B_EDGE='#526E89';M_EDGE='#98A5B1';T_EDGE='#698B87';G_EDGE='#A48D62';R_EDGE='#A5746D'
PALETTE={'ideaagent':B,'baseline':M,'auxiliary':T,'pending':G,'risk':R,'grid':L,
         'text':TEXT,'muted_text':MUTED}
plt.rcParams.update({'font.family':'Arial','font.size':16,'axes.titlesize':19,'axes.labelsize':17,
 'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':AXIS,'axes.labelcolor':TEXT,
 'axes.linewidth':1.0,'text.color':TEXT,'xtick.color':MUTED,'ytick.color':MUTED,'figure.facecolor':'white',
 'axes.facecolor':'white','savefig.facecolor':'white','svg.fonttype':'none'})
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def finish(fig,name):
 fig.savefig(IM/(name+'.png'),dpi=180,bbox_inches='tight',pad_inches=.15)
 fig.savefig(IM/(name+'.svg'),bbox_inches='tight',pad_inches=.15)
 fig.savefig(IM/(name+'.pdf'),bbox_inches='tight',pad_inches=.15)
 plt.close(fig)

# Fixed-query historical count comparison, no quality annotation.
fixed=load(ROOT/'artifacts/figures/speaker-attributions/research-audit-20261130/evidence/fixed-query-historical-recount.json')
fig,aa=plt.subplots(1,3,figsize=(15,4.0),layout='constrained')
metric_colors=[B,T,G];metric_edges=[B_EDGE,T_EDGE,G_EDGE]
for ax,vals,title,unit,current_color,current_edge in zip(aa,[[15,50],[4,4],[8,8]],['Returned source records','Tasks with cited suggestions','Distinct cited URLs'],['Records','Tasks (of 5)','Exact URLs'],metric_colors,metric_edges):
 ax.bar(['Earlier cap','Cap removed'],vals,color=[M,current_color],edgecolor=[M_EDGE,current_edge],linewidth=1.1,width=.36)
 ax.set_ylim(0,max(vals)*1.25);ax.set_ylabel(unit);ax.set_title(title,pad=18)
 for i,v in enumerate(vals):ax.text(i,v+max(vals)*.04,str(v),ha='center',fontweight='bold',fontsize=24)
finish(fig,'fixed_query_counts')

# Real current pipeline latency, excludes ASR and human waiting.
replay=load(EV/'current_public_replay/metrics.json')
fig,ax=plt.subplots(figsize=(13.4,3.2),layout='constrained')
left=0
stage_colors=[B,T,G,M]
stage_edges=[B_EDGE,T_EDGE,G_EDGE,M_EDGE]
for (key,val),color,edge in zip(replay['seconds'].items(),stage_colors,stage_edges):
 ax.barh([0],[val],left=left,color=color,edgecolor=edge,linewidth=1.0,height=.32,label=key.capitalize())
 if val>1:ax.text(left+val/2,0,f'{val:.1f}s',ha='center',va='center',color=TEXT,fontsize=22,fontweight='bold')
 left+=val
ax.text(left+.35,0,f'{left:.1f}s',va='center',fontsize=24,fontweight='bold',color=B_EDGE)
ax.set_xlim(0,32);ax.set_yticks([]);ax.set_xlabel('Wall-clock seconds after saved transcript loading')
ax.legend(ncols=4,loc='upper center',bbox_to_anchor=(.5,-.35),frameon=False)
finish(fig,'current_stage_time')

# Given-question localization, objective public labels.
q=load(EV/'qmsum_current.json')
fig,ax=plt.subplots(figsize=(12.4,4.4),layout='constrained')
names=list(q['meeting_scores']);xs=np.arange(len(names));w=.24
a=[100*q['meeting_scores'][n]['deepseek_p5'] for n in names]
b=[100*q['meeting_scores'][n]['bm25_p5'] for n in names]
ax.bar(xs-w/2,b,width=w,color=M,edgecolor=M_EDGE,linewidth=1.0,label='BM25')
ax.bar(xs+w/2,a,width=w,color=B,edgecolor=B_EDGE,linewidth=1.0,label='DeepSeek flash')
ax.set_xticks(xs,names);ax.set_ylim(0,105);ax.set_ylabel('Precision@5 (%)')
for x,v in zip(xs+w/2,a):ax.text(x,v+2,f'{v:.0f}',ha='center',fontsize=15)
for x,v in zip(xs-w/2,b):ax.text(x,v+2,f'{v:.0f}',ha='center',fontsize=15,color=MUTED)
ax.legend(ncols=2,frameon=False,loc='upper center',bbox_to_anchor=(.5,1.2))
finish(fig,'qmsum_meeting_p5')

# Saved historical 15-meeting task deliveries, scope labelled on slide.
ami=load(ROOT/'artifacts/figures/speaker-attributions/research-audit-20261130/evidence/ami15-historical-recount.json')
fig,ax=plt.subplots(figsize=(10.5,4.5),layout='constrained')
labels=['Planned','Search executed','URLs returned','Cited suggestion']
vals=[64,61,61,61]
ax.barh(labels[::-1],vals[::-1],color=[G,T,B,M],edgecolor=[G_EDGE,T_EDGE,B_EDGE,M_EDGE],linewidth=1.0,height=.34)
for i,v in enumerate(vals[::-1]):ax.text(v+.65,i,f'{v} / 64',va='center',fontsize=21,fontweight='bold')
ax.set_xlim(0,75);ax.set_xlabel('Tasks');ax.set_xticks([0,16,32,48,64])
finish(fig,'ami15_delivery')

# URL denominators are different across panels: exact global vs per-meeting sum.
fig,aa=plt.subplots(1,2,figsize=(13.2,4.2),layout='constrained')
vals=[347,16,217]
aa[0].bar(['2xx','404 / 410','Inconclusive'],vals,color=[T,R,M],edgecolor=[T_EDGE,R_EDGE,M_EDGE],linewidth=1.0,width=.42)
aa[0].set_ylim(0,430);aa[0].set_ylabel('Globally distinct exact URLs (n=580)')
for i,v in enumerate(vals):aa[0].text(i,v+12,str(v),ha='center',fontsize=19)
aa[1].barh(['Retrieved','Report layer'],[580,580],color=M,edgecolor=M_EDGE,linewidth=1.0,height=.30,label='Report / retrieval URLs')
aa[1].barh(['Suggestion citations'],[184],color=B,edgecolor=B_EDGE,linewidth=1.0,height=.30,label='Actually cited in suggestions')
aa[1].set_xlim(0,690);aa[1].set_xlabel('Globally distinct exact URLs')
for i,v in enumerate([580,580,184]):aa[1].text(v+12,i,str(v),va='center',fontsize=21,fontweight='bold')
aa[1].invert_yaxis()
finish(fig,'url_scope_health')

# Speaker audit: recompute from saved CSV, no extraction or threshold changes.
import csv
scores=list(csv.DictReader((ROOT/'experiments/speaker-threshold-pilot/artifacts/legacy-audit-20261127/scores.csv').open(encoding='utf-8-sig')))
valid=[r for r in scores if r['valid']=='True' and r['split']!='self_control']
fig,aa=plt.subplots(1,2,figsize=(13.6,4.4),layout='constrained')
for i,r in enumerate(valid):
 v=float(r['cosine']);c=T if r['comparison']=='same' else R
 aa[0].scatter([v],[i],s=150,color=c,edgecolor=T_EDGE if r['comparison']=='same' else R_EDGE,linewidth=1.1,zorder=3)
 aa[0].text(v+.025,i,f'{v:.3f}',va='center',fontsize=16)
aa[0].set_yticks(range(len(valid)),[r['meeting']+' '+r['cluster'].replace('SPEAKER_','S') for r in valid])
aa[0].axvline(.5,color='#8794A0',linestyle='--',linewidth=1.5)
aa[0].set_xlim(-.02,1.1);aa[0].set_xlabel('Cosine similarity');aa[0].set_title('Saved comparisons (2 same, 4 different)')
hold=[r for r in valid if r['split']=='holdout']
ths=np.linspace(0,1,1001)
fa=[sum(float(r['cosine'])>=t for r in hold if r['comparison']=='different')/3 for t in ths]
fr=[sum(float(r['cosine'])<t for r in hold if r['comparison']=='same') for t in ths]
aa[1].plot(ths,np.array(fa)*100,color=R_EDGE,label='False accept (n=3)',lw=2)
aa[1].plot(ths,np.array(fr)*100,color=T_EDGE,label='False reject (n=1)',lw=2)
aa[1].axvspan(.1207433223,.893317376,color=T,alpha=.16)
aa[1].axvline(.5,color='#8794A0',linestyle='--',linewidth=1.5)
aa[1].set(xlim=(0,1),ylim=(-3,105),xlabel='Cosine threshold',ylabel='Observed error (%)',title='Tiny holdout has no unique optimum')
aa[1].legend(frameon=False,fontsize=13,loc='center right')
finish(fig,'speaker_audit')

# HAR confusion matrix from the current target runtime, no new training.
h=load(EV/'har_current.json');cm=np.array(h['confusion_matrix']);row=cm/cm.sum(axis=1,keepdims=True)
fig,ax=plt.subplots(figsize=(9.5,6.3),layout='constrained')
muted_sage=mcolors.LinearSegmentedColormap.from_list('muted_sage',['#F5F8F7','#DFEAE7','#B9D0CB',T])
im=ax.imshow(row,cmap=muted_sage,vmin=0,vmax=1)
labs=['Walk','Upstairs','Downstairs','Sit','Stand','Lie']
ax.set_xticks(range(6),labs,rotation=25,ha='right');ax.set_yticks(range(6),labs)
ax.set_xlabel('Predicted class');ax.set_ylabel('True class')
for i in range(6):
 for j in range(6):
  ax.text(j,i,str(cm[i,j]),ha='center',va='center',fontsize=14,color=TEXT)
finish(fig,'har_confusion')

manifest={'palette':PALETTE,'figure_data':{
 'fixed_query_counts':'Historical saved pair, no human quality labels',
 'current_stage_time':'Fresh real API replay; no ASR; no-human-answer assumptions branch',
 'qmsum_meeting_p5':'Fresh 30 real API calls and deterministic BM25; official labels',
 'ami15_delivery':'Historical task status recount; not current end-to-end success',
 'url_scope_health':'Historical HTTP outcomes, exact URL strings',
 'speaker_audit':'Saved tiny pilot scores; paused experiment not resumed',
 'har_confusion':'Fresh .venv TFLite inference on 2947 public windows'},
 'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in IM.glob('*.png')}}
(EV/'figure_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print('FIGURES',len(manifest['files']))
