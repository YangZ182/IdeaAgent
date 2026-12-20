"""One real API replay of an existing public AMI transcript, without human answers."""
import sys,json,time
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT / "src"))
sys.path.insert(0,str(ROOT))
sys.stdout.reconfigure(encoding='utf-8')
import idea_agent as app

out=Path(__file__).resolve().parent/'evaluation/current_public_replay'
out.mkdir(parents=True,exist_ok=True)
source=ROOT/'.idea-agent/c416cd53-97fe-46ad-89a4-d966e60c0a88/audio.json'
chunks=app.load_transcript(source)
seconds={'planning':0.,'retrieval':0.,'synthesis':0.,'rendering':0.}
def timed(fn,stage):
    def run(*a,**kw):
        start=time.perf_counter()
        try:return fn(*a,**kw)
        finally:seconds[stage]+=time.perf_counter()-start
    return run

start=time.perf_counter()
try:
    with app.track_calls(out):
        plan=timed(app.plan_research,'planning')(chunks,allow_user_questions=False)
        app.save_json(out/'plan.json',plan.model_dump())
        print('PLAN_TASKS',len(plan.tasks),flush=True)
        start_generation=time.perf_counter()
        with patch.object(app,'execute_task',timed(app.execute_task,'retrieval')),patch.object(app,'synthesize_research',timed(app.synthesize_research,'synthesis')):
            app.generate_result(out,chunks,plan)
        seconds['rendering']=max(0,time.perf_counter()-start_generation-seconds['retrieval']-seconds['synthesis'])
    data=json.loads((out/'research.json').read_text(encoding='utf-8'))
    taskrows=[]
    for t in data['tasks']:
        sources={s['id']:s['url'] for s in t['sources']}
        cited=(t.get('suggestion') or {}).get('source_ids',[])
        taskrows.append({'id':t['task_id'],'status':t['status'],'source_type':t['source_type'],
                         'retrieved':len(set(sources.values())),
                         'cited':len({sources[x] for x in cited if x in sources})})
    result={'run_at':datetime.now(timezone.utc).isoformat(),'runtime':sys.executable,
        'input':str(source),'chunks':len(chunks),'seconds':seconds,'wall_seconds':time.perf_counter()-start,
        'scope':'One public AMI saved transcript; actual model/search/synthesis; no ASR; allow_user_questions=False; assumptions not human confirmation',
        'tasks':taskrows,'assumptions':plan.assumptions,'quality_judge':None}
except Exception as e:
    result={'runtime':sys.executable,'status':'failed','error':f'{type(e).__name__}: {e}','seconds':seconds}
(out/'metrics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
