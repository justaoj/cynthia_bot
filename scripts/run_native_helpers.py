"""Checkpointed ordered native-helper programme, including authorized public play.

Credentials remain only in this process environment and authentication clients.
Every non-auth child gets an environment with credential variables removed.
"""
import fcntl,json,os,re,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,CHECKPOINT,digest
PYTHON=str(ROOT/'.venv/bin/python3');STATE=ROOT/'runs/pipeline/native_helpers.json'
class Pipeline:
 def __init__(self):
  self.state=json.loads(STATE.read_text()) if STATE.exists() else {'finished':False,'phases':{},'qualified':[],'events':[]};self.logs=ROOT/'runs/pipeline/native_helper_logs';self.logs.mkdir(parents=True,exist_ok=True)
  if self.state.get('failure'):self.state.setdefault('prior_failures',[]).append({'recorded_at':self.state.get('updated'),'failure':self.state.pop('failure')})
  self.state['coordinator']={'pid':os.getpid(),'source_sha256':digest(Path(__file__)),'execution_order':['timer_validation','public_ladder','full_native_response','expert_iteration']}
 def env(self,auth=False):
  env=dict(os.environ)
  if not auth:env={k:v for k,v in env.items() if 'PASSWORD' not in k.upper() and k!='CYNTHIA_PS_USERNAME'}
  env.update(PYTHONPATH=str(ROOT/NATIVE)+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1');return env
 def save(self,stage,active=None):
  self.state.update(stage=stage,active=active,updated=time.time());atomic(STATE,self.state)
  block='''<!-- CYNTHIA_CURRENT_START -->
# Current status — ladder timing and native helpers

Corrected Snow/ability floor remains the default. Equal-compute tests keep500ms/K4/one native worker/thread per side. Target>=55% versus Foul Play with paired95%lower>50%. No alternative engine builds or standalone Python search. At most3 concurrent games; paired SPRT uses the first completed precommitted pair-prefix crossing and retains all in-flight results as audit evidence.

'''
  for key,p in self.state['phases'].items():block+=f"- {key}: **{p['verdict']}** — {p['summary']}\n"
  block+=f"\nActive: `{stage}`. "+(json.dumps(active,separators=(',',':')) if active else '')
  block+='''

Ordered work: frozen2/4/8s curve →50local games on the real Showdown rated timer →100dedicated-account public ladder games immediately after timer safety passes →full4x4 native response screen/SPRT →at least200000 corrected-floor2s expert labels, width256/three-layer training and gated blends. External400/500ms confirmations only after position and both internal SPRT gates. Expert-network readiness>=60%; helpers still must beat75.25% floor agreement before games. One independent score/CI/compute review per test. Credentials are held only in process memory/environment; no public game before local timer safety passes. README remains documentation.

Evidence/checkpoints: `runs/pipeline/native_helpers.json`, `runs/positions/ladder_budgets/`, `runs/eval/ladder_timer_deadline_50/`, `runs/positions/full_response/`, `runs/datasets/expert_iteration/`, `runs/models/expert_iteration/`, `runs/ladder/time_manager_100/`.
<!-- CYNTHIA_CURRENT_END -->'''
  p=ROOT/'STATUS.md';old=p.read_text();new=re.sub(r'<!-- CYNTHIA_CURRENT_START -->.*?<!-- CYNTHIA_CURRENT_END -->',lambda _:block,old,count=1,flags=re.S)
  if new==old and '<!-- CYNTHIA_CURRENT_START -->' not in old:new=block+'\n\n'+old
  p.write_text(new)
 def call(self,module,args,name,progress=None,auth=False):
  command=[PYTHON,'-u','-m',module,*args];path=self.logs/(name+'.log')
  with path.open('a') as log:
   proc=subprocess.Popen(command,cwd=ROOT,env=self.env(auth),stdout=log,stderr=subprocess.STDOUT)
   while proc.poll() is None:
    active={'pid':proc.pid,'log':str(path.relative_to(ROOT))}
    if progress and (ROOT/progress).exists():
     try:active['progress']=json.loads((ROOT/progress).read_text())
     except ValueError:pass
    self.save(module,active);time.sleep(10)
   if proc.returncode:raise RuntimeError(f'{module} exited{proc.returncode}; see{path.relative_to(ROOT)}')
 def phase(self,key,verdict,summary,evidence,problems,next_step):
  if key in self.state['phases']:return
  item={'verdict':verdict,'summary':summary,'evidence':evidence,'problems':problems,'next':next_step};self.state['phases'][key]=item;self.state['events'].append({'phase':key,**item});self.save(key)
  with (ROOT/'STATUS.md').open('a') as f:f.write(f"\n## {key}: {verdict}\n- Built: {summary}\n- Evidence: {', '.join(evidence)}\n- Problems: {problems}\n- Next: {next_step}\n")
  # Commit only the requested record paths; never sweep up user edits.
  subprocess.run(['git','add','--','STATUS.md','DECISIONS.md'],cwd=ROOT,env=self.env(),stdout=subprocess.DEVNULL,check=True)
  subprocess.run(['git','commit','--only','STATUS.md','DECISIONS.md','-m',f'Record {key} {verdict}'],cwd=ROOT,env=self.env(),stdout=subprocess.DEVNULL,check=True)
  print(json.dumps({'phase':key,**item}),flush=True)
 def positions(self,kinds,checkpoint,folder):
  if not (ROOT/folder/'report.json').exists():self.call('scripts.score_native_helpers',['--kinds',*kinds,'--checkpoint',checkpoint,'--output',folder],Path(folder).name,str(Path(folder)/'progress.json'))
  return json.loads((ROOT/folder/'report.json').read_text())
 def trials(self,kind,checkpoint,folder,index):
  proof=str(Path(folder)/(kind.replace(':','_')+'.verification.json'));gate=json.loads((ROOT/proof).read_text());assert gate['verified']
  if not gate['passes_position_gate']:return []
  previous=None;trials=[]
  for budget,offset in ((100,32000+index*1000),(500,32400+index*1000)):
   path=f"runs/eval/native_helpers/{kind.replace(':','_')}_{budget}ms.json";args=['--candidate',kind,'--checkpoint',checkpoint,'--budget-ms',str(budget),'--pair-offset',str(offset),'--position-proof',proof,'--output',path]
   if previous:args+=['--screen-proof',previous]
   if not (ROOT/path).exists():self.call('scripts.evaluate_native_helpers',args,Path(path).stem,str(Path(path).with_suffix('.progress.json')))
   r=json.loads((ROOT/path).read_text());previous=str(Path(path).with_suffix('.verification.json'));v=json.loads((ROOT/previous).read_text());assert v['verified'];trials.append({k:r[k] for k in ('candidate','games','wins','losses','ties','score','ci95_paired','sprt','operations','internal_gate_pass')});trials[-1].update(budget_ms=budget,report=path)
   if not r['internal_gate_pass']:break
   if budget==500:
    entry={'candidate':kind,'checkpoint':checkpoint,'sprt_proof':previous,'index':index}
    if entry not in self.state['qualified']:self.state['qualified'].append(entry);self.save('helper_qualified')
    self.external(entry)
  return trials
 def external(self,entry):
  kind=entry['candidate'];folder=f"runs/eval/native_helpers/{kind.replace(':','_')}_vs_foulplay_400"
  if not (ROOT/folder/'verification.json').exists():self.call('scripts.confirm_native_helper',['--candidate',kind,'--checkpoint',entry['checkpoint'],'--sprt-proof',entry['sprt_proof'],'--output',folder,'--pair-offset',str(50000+entry['index']*1000)],Path(folder).name)
  r=json.loads((ROOT/folder/'report.json').read_text());self.state.setdefault('external',{})[kind]={k:r[k] for k in ('games','wins','losses','ties','score','ci95_paired','operations','target_gate_pass')};self.save('external_confirmation_complete')
 def describe(self,r,trials):
  text=[]
  for kind,p in r['results'].items():
   line=f"{kind} agreement{p['agreement_count']}/2000={p['agreement']:.2%}, floor1505/2000=75.25%"
   for t in trials:
    if t['candidate']==kind:line+=f"; vs corrected floor{t['budget_ms']}ms {t['wins']}-{t['losses']}-{t['ties']}/{t['games']},score{t['score']:.2%},paired95%CI{t['ci95_paired']},SPRT{t['sprt']['decision']},stop{t['sprt']['stopping_game']}"
   text.append(line)
  return ' | '.join(text)
 def run(self):
  if self.state.get('finished'):return
  if '1_ladder_time_manager' not in self.state['phases']:
   curve=ROOT/'runs/positions/ladder_budgets'
   while not (curve/'verification.json').exists():
    job=json.loads((curve/'job.json').read_text());pid=job.get('pid')
    try:os.kill(pid,0)
    except (ProcessLookupError,TypeError):
     self.call('scripts.measure_ladder_budgets',[],'ladder_curve','runs/positions/ladder_budgets/progress.json');break
    progress=json.loads((curve/'progress.json').read_text());self.save('waiting_for_2_4_8_second_curve',progress);time.sleep(15)
   report=json.loads((curve/'report.json').read_text());proof=json.loads((curve/'verification.json').read_text());assert proof['verified']
   self.call('scripts.verify_ladder_timer',[],'ladder_timer_deadline_50')
   from cynthia.client.ladder_gate import approved
   assert approved();timer=json.loads((ROOT/'runs/eval/ladder_timer_deadline_50/report.json').read_text());bestpath=ROOT/'runs/current_best.json';best=json.loads(bestpath.read_text());best['ladder_time_profile']={'enabled':True,'implementation':'cynthia.engine.ladder_time.LadderFloor','maximum_ms':8000,'remaining_bank_fraction':.08,'close_visit_gap':.15,'worlds':4,'safety_proof':'runs/eval/ladder_timer_deadline_50/verification.json','fixed_budget_comparisons_unchanged_ms':500};best['entrypoint_source_sha256_current']=digest(ROOT/'cynthia/client/main.py');atomic(bestpath,best)
   line='; '.join(f"{int(b)//1000}s agreement{v['agreement_count']}/2000={v['agreement']:.2%},Wilson95%CI{v['ci95_wilson']}" for b,v in report['results'].items())
   self.phase('1_ladder_time_manager','PASSED',line+'; zero timer losses/decision timeouts/choice errors in50 local games; canonical ladder profile enabled',['runs/positions/ladder_budgets/report.json','runs/eval/ladder_timer_deadline_50/report.json','runs/eval/ladder_timer_deadline_50/verification.json'],'Ladder compute is adaptive and unequal to the500ms control; this is timing safety, not strength promotion','dedicated-account public ladder immediately')
  if '4_public_ladder' not in self.state['phases']:
   if not all(os.environ.get(k) for k in ('CYNTHIA_PS_USERNAME','CYNTHIA_PS_PASSWORD')):raise RuntimeError('Dedicated ladder credentials missing; all local work saved')
   self.call('scripts.run_public_ladder',[],'public_ladder','runs/ladder/time_manager_100/progress.json',auth=True)
   r=json.loads((ROOT/'runs/ladder/time_manager_100/report.json').read_text());assert r['complete'] and r['final_rating_recorded'],'Public games saved, but final rating notification is missing'
   self.phase('4_public_ladder','COMPLETED',f"vs public Gen9 random ladder opponents {r['wins']}-{r['losses']}-{r['ties']}/{r['games']},score{r['score']:.2%},Wilson95%CI{r['ci95_wilson']};server-announced Elo{r['initial_rating']}→{r['final_rating']}",['runs/ladder/time_manager_100/report.json','runs/ladder/time_manager_100/verification.json'],'Uncontrolled live opponents and adaptive compute; this is not an equal-compute Foul Play comparison','full unpruned native response screen, then expert training')
  if '2_full_native_response' not in self.state['phases']:
   kinds=['fullresponse:0','fullresponse:0.25','fullresponse:0.5'];folder='runs/positions/full_response';r=self.positions(kinds,CHECKPOINT,folder);trials=[]
   for index,kind in enumerate(kinds):trials+=self.trials(kind,CHECKPOINT,folder,index)
   self.state['response_trials']=trials;self.phase('2_full_native_response','COMPLETED',self.describe(r,trials),[folder+'/report.json'],'Complete payoff estimates use one native chance sample per cell; gate failures are retained and do not qualify for games','expert iteration collection/training')
  if '3_expert_iteration' not in self.state['phases']:
   dataset='runs/datasets/expert_iteration';models='runs/models/expert_iteration'
   if not (ROOT/dataset/'report.json').exists():self.call('scripts.collect_expert_iteration',[],'expert_collection',dataset+'/progress.json')
   if not (ROOT/models/'report.json').exists():self.call('scripts.train_expert_iteration',[],'expert_training',models+'/progress.json')
   checkpoint=str(Path(models)/'best.pt');folder='runs/positions/expert_network';r=self.positions(['expert-network'],checkpoint,folder);p=r['results']['expert-network'];trials=[]
   text=self.describe(r,[])+'; readiness'+('PASSED' if p['passes_network_readiness_gate'] else 'FAILED')
   evidence=[dataset+'/report.json',models+'/report.json',folder+'/report.json']
   if p['passes_network_readiness_gate']:
    kinds=['expert-blend:0.1','expert-blend:0.2','expert-blend:0.3'];folder='runs/positions/expert_blends';blends=self.positions(kinds,checkpoint,folder)
    for index,kind in enumerate(kinds,3):trials+=self.trials(kind,checkpoint,folder,index)
    text+='; '+self.describe(blends,trials);evidence.append(folder+'/report.json')
   self.state['expert_trials']=trials;self.phase('3_expert_iteration','COMPLETED',text,evidence,'Network readiness and internal gates are separate; default remains the corrected floor','retain corrected floor and report qualified helper evidence')
  self.state['finished']=True;self.state['target_reached']=any(r.get('target_gate_pass') for r in self.state.get('external',{}).values());self.save('prescribed_sequence_finished')

def main():
 STATE.parent.mkdir(parents=True,exist_ok=True);lock=STATE.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);p=Pipeline()
 try:p.run()
 except BaseException as e:
  p.state['failure']={'type':type(e).__name__,'message':str(e)};p.save('stopped_on_failure');raise
if __name__=='__main__':main()
