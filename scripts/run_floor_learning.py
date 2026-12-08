"""Continue the user's ordered floor/learning program with resumable checkpoints."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1];STATE=ROOT/'runs/pipeline/floor_learning.json'
def read(path):
 try:return json.loads((ROOT/path).read_text())
 except (FileNotFoundError,ValueError):return {}

def status(state,headline,detail):
 path=ROOT/'STATUS.md';text=path.read_text();a=text.index('<!-- CYNTHIA_CURRENT_START -->');b=text.index('<!-- CYNTHIA_CURRENT_END -->')+len('<!-- CYNTHIA_CURRENT_END -->');completed=state.get('completed',{});lines=[]
 for key,r in completed.items():lines.append(f"- {key}: {r['wins']}–{r['losses']}/{r['games']}, {100*r['score']:.2f}%, paired95%CI[{100*r['ci95_paired'][0]:.2f}%,{100*r['ci95_paired'][1]:.2f}%]. {r['verdict']}. Evidence:`{r['report']}`.")
 body=f'''<!-- CYNTHIA_CURRENT_START -->
# Current status — {headline}

{detail}

Default floor is SnowAbilityDamageFloor, including all inherited ability fixes,500ms/K4/fixedargmax/one worker-thread. `runs/current_best.json` records its accepted400-game floor-parity evidence. User decisions2026-12-08: opponent failures are reported separately; only Cynthia failures count against its zero-failure requirement; exact damage parity is informational; one independent recompute per400-game run. External target stays>=55% with paired95%lower>50%.

{chr(10).join(lines)}

Ordered work: a)1000ms-total-per-player Foul Play400; b)action-likelihood weighting internal400 versus the promoted500ms floor, then learning search internal400 versus that same floor; only an internally qualified component may enter a later Foul Play run. Both internal comparisons use500ms total/K4/N1 and fixed paired seeds/sides. Checkpoint:`runs/pipeline/floor_learning.json`.

Status is maintained here only. README.md remains documentation and has not been edited by this work.
<!-- CYNTHIA_CURRENT_END -->''';path.write_text(text[:a]+body+text[b:])

def execute(state,stage,args,log):
 state.update(stage=stage,active_command=[sys.executable,'-u',*args],active_started_epoch=time.time());atomic(STATE,state)
 with (ROOT/log).open('a') as stream:
  p=subprocess.Popen(state['active_command'],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=stream,stderr=subprocess.STDOUT);state['active_pid']=p.pid;atomic(STATE,state)
  while p.poll() is None:time.sleep(5)
 state.pop('active_pid',None);atomic(STATE,state)
 if p.returncode:raise RuntimeError(stage+' failed; see '+log)

def summary(path,verdict):
 d=read(path);return {**{k:d[k] for k in ['wins','losses','games','score','ci95_paired']},'report':path,'verdict':verdict}

def main():
 state=read('runs/pipeline/floor_learning.json');state.setdefault('completed',{});state.pop('error',None)
 try:
  if 'a_1000ms' not in state['completed']:
   state['stage']='waiting_for_a_external_completion';atomic(STATE,state)
   while True:
    d=read('runs/eval/floor_1000ms_vs_foulplay_400.json')
    if d.get('games')==400 and d.get('supervision',{}).get('finished'):break
    time.sleep(10)
   proof='runs/pipeline/floor_1000ms_verification.json'
   if not read(proof):execute(state,'verifying_a_once',['-m','scripts.verify_external','--report','runs/eval/floor_1000ms_vs_foulplay_400.json','--proof',proof,'--precommit','runs/pipeline/floor_1000ms_precommit.json'],'runs/eval/floor_1000ms_verification.log')
   verification=read(proof);assert verification['record_integrity_verified'];assert verification['report_sha256']==hashlib.sha256((ROOT/'runs/eval/floor_1000ms_vs_foulplay_400.json').read_bytes()).hexdigest()
   acceptance=verification['current_user_acceptance'];holds=acceptance['valid_400_game_evidence'] and d['score']>=.47;state['completed']['a_1000ms']=summary('runs/eval/floor_1000ms_vs_foulplay_400.json','PASSED higher-compute floor check' if holds else 'FAILED higher-compute floor check');atomic(STATE,state)
   best=read('runs/current_best.json');best['higher_compute_check']={'report':'runs/eval/floor_1000ms_vs_foulplay_400.json','independent_verification':proof,'holds':holds};atomic(ROOT/'runs/current_best.json',best);status(state,'step a completed; learned preflight next','Higher-compute result saved and independently verified once. Preparing learned adapters before any internal400.')
   print(json.dumps({'step_completed':'a','result':state['completed']['a_1000ms']},ensure_ascii=False),flush=True)
  if not state.get('component_regression_passed'):
   status(state,'learned-component regression checks','Step a is complete. Run one full regression suite; each component transport check occurs immediately before its own internal400, in the requested order.')
   execute(state,'component_regression_tests',['-m','pytest','-q'],'runs/floor_components_full_tests.log')
   state['component_regression_passed']=True;atomic(STATE,state)
  for key,kind,offset in [('b_action_likelihood','actionlikelihood',16000),('b_learning_search','learningsearch',16400)]:
   if key in state['completed']:continue
   transport=f'runs/eval/{kind}_floor_transport_2.json';transport_offset=15200 if kind=='actionlikelihood' else 15400
   if not read(transport):execute(state,'preflight_'+kind,['-m','scripts.evaluate_components','--candidate',kind,'--games','2','--pair-offset',str(transport_offset),'--workers','1','--output',transport],f'runs/eval/{kind}_floor_transport_2.log')
   checked=read(transport);assert checked['complete'] and checked['games']==2 and not any(checked['operations'].values()) and checked['source_unchanged'],kind+' transport failed'
   output=f'runs/eval/{kind}_vs_promoted_floor_400.json';proof=f'runs/pipeline/{kind}_floor_verification.json'
   status(state,key+' running',f'{kind} versus the promoted Snow/ability floor: **0/400 games completed**,500ms total/K4/N1 each. Fixedargmax; checkpoint replays_full_pool_v2/model_100.pt. No partial strength score is inspected. No learned Foul Play run is allowed without its internal paired95%lower>50% and zero Cynthia failures.')
   if not read(output):execute(state,key,['-m','scripts.evaluate_components','--candidate',kind,'--games','400','--pair-offset',str(offset),'--workers','4','--output',output],f'runs/eval/{kind}_vs_promoted_floor_400.log')
   if not read(proof):execute(state,'verifying_'+key+'_once',['-m','scripts.verify_internal','--report',output,'--proof',proof],f'runs/eval/{kind}_floor_verification.log')
   v=read(proof);assert v['verified'];d=read(output);state['completed'][key]=summary(output,'PASSED internal gate; external eligible' if v['internal_gate_pass'] else 'FAILED internal gate; no external run');atomic(STATE,state);status(state,key+' completed','The full400-game internal comparison and its one independent verification are complete. The next component remains subject to the same gate.');print(json.dumps({'step_completed':key,'result':state['completed'][key]},ensure_ascii=False),flush=True)
  qualified=[key for key,r in state['completed'].items() if key.startswith('b_') and r['verdict'].startswith('PASSED')];state.update(stage='qualified_external_ready' if qualified else 'finished_no_learned_external_eligible',qualified_components=qualified,finished=not qualified);atomic(STATE,state);status(state,'learned internal comparisons completed',('Internally qualified components await their authorized external evaluation: '+', '.join(qualified)) if qualified else 'Neither learned component qualified for a Foul Play run. The promoted Snow/ability floor remains the default. External superiority target is unchanged.');print(json.dumps({'stage':state['stage'],'qualified_components':qualified}),flush=True)
 except BaseException as error:
  state.update(stage='failed',error={'type':type(error).__name__,'message':str(error)});atomic(STATE,state);raise
if __name__=='__main__':
 with (ROOT/'runs/pipeline/floor_learning.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);main()
