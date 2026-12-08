"""Launch fixed damage-only trials after correctness and predecessor resources."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.supported_input_gate_v63 import tracker_gate_passes
from scripts.internal_review_v64 import read,unchanged,completed_gate,verify
from scripts.internal_review_v41 import completed_gate as previous_completed_gate
ROOT=Path(__file__).resolve().parents[1]

def prerequisites(pre):
 if any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in pre['precommitted_runtime_and_controller_hashes'].items()):return False
 reports=[read(p) for p in pre['correctness']]
 if any(r and (not r.get('gate_pass') or not unchanged(r)) for r in reports):return False
 if not all(reports):return None
 if not read(pre['world_holdout']).get('seed_domains_disjoint') or not read(pre['damage_holdout']).get('seed_domains_disjoint'):return False
 for path in pre['internal_smokes']:
  r=read(path)
  if not r:return None
  try:verify(r,2,True)
  except (AssertionError,KeyError,TypeError):return False
 smoke=read(pre['external_smoke'])
 if not smoke:return None
 if not smoke.get('complete') or not smoke['equal_compute_verified'] or not smoke['source_unchanged'] or any(smoke[k] for k in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors')):return False
 for hashes in [smoke['settings']['source_hashes']]+[r['settings']['source_hashes'] for r in smoke['partitions']]:
  if any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in hashes.items()):return False
 return tracker_gate_passes()



def predecessor_goal_reached():
 for prefix,review_module in [('borrowed_damage','scripts.internal_review_v33'),('cached_pp','scripts.internal_review_v41'),('known_clocks','scripts.internal_review_v49'),('conditional_recovery','scripts.internal_review_v53')]:
  previous=read('runs/eval/'+prefix+'_500_vs_foulplay_400.json')
  if previous.get('external_better_than_foulplay_gate_pass'):
   import importlib
   completed=importlib.import_module(review_module).completed_gate
   if all(completed('runs/eval/'+prefix+'_vs_'+name,True) is True for name in ('parent','floor')):return True
 return False


def main():
 status=ROOT/'runs/pipeline/supported_k1_studies_v64.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);pre=read('runs/pipeline/supported_k1_trials_v64.json');state={'stage':'waiting_for_all_correctness','finished':False,'no_promotion':True,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
 while True:
  ready=prerequisites(pre)
  if ready is False:state.update(stage='rejected_correctness',finished=True,no_strength_games_started=True);atomic(status,state);return
  if ready is True:break
  time.sleep(5)
 state['stage']='waiting_for_predecessor_studies_and_external';atomic(status,state)
 while not read('runs/pipeline/conditional_recovery_studies_v53.json').get('finished') or not read('runs/pipeline/conditional_recovery_external_launch_v53.json').get('finished'):time.sleep(5)
 if predecessor_goal_reached():
  state.update(stage='predecessor_satisfied_target_no_followup',finished=True,no_strength_games_started=True);atomic(status,state);return
 if prerequisites(pre) is not True:raise RuntimeError('Correctness changed while waiting')
 if any((ROOT/t['screen']).exists() for t in pre['trials']):raise RuntimeError('Existing screen must be reviewed rather than restarted')
 env={**os.environ,'PYTHONPATH':str(ROOT)};children=[];os.nice(10)
 for trial in pre['trials']:
  command=[sys.executable,'-u','scripts/evaluate_supported_k1_v64.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
  with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_supported_k1_study_v64.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_supported_k1_v64.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid});state['stage']='running_fixed_screens_and_extensions';atomic(status,state)
 for screen,extension in children:
  if screen.wait() or extension.wait():raise RuntimeError('Study process failed; preserve journal and review')
 state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
