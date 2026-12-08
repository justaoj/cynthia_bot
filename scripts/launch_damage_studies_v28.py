"""Launch fixed damage-only trials after correctness and predecessor resources."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
from scripts.internal_review_v21 import read,unchanged,completed_gate
ROOT=Path(__file__).resolve().parents[1]

def prerequisites(pre):
 reports=[read(p) for p in pre['correctness']]
 if any(r and (not r.get('gate_pass') or not unchanged(r)) for r in reports):return False
 if not all(reports):return None
 if not read(pre['world_holdout']).get('seed_domains_disjoint') or not read(pre['damage_holdout']).get('seed_domains_disjoint'):return False
 for path in pre['internal_smokes']:
  r=read(path)
  if not r:return None
  if r.get('games')!=2 or r['crashes'] or r['timeouts'] or not unchanged(r) or not r['equal_compute']:return False
 smoke=read(pre['external_smoke'])
 if not smoke:return None
 if not smoke.get('complete') or not smoke['equal_compute_verified'] or not smoke['source_unchanged'] or any(smoke[k] for k in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors')):return False
 for hashes in [smoke['settings']['source_hashes']]+[r['settings']['source_hashes'] for r in smoke['partitions']]:
  if any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in hashes.items()):return False
 return tracker_gate_passes()


def main():
 status=ROOT/'runs/pipeline/damage_search_studies_v28.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);pre=read('runs/pipeline/damage_search_trials_v28.json');state={'stage':'waiting_for_all_correctness','finished':False,'no_promotion':True,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
 while True:
  ready=prerequisites(pre)
  if ready is False:state.update(stage='rejected_correctness',finished=True,no_strength_games_started=True);atomic(status,state);return
  if ready is True:break
  time.sleep(5)
 state['stage']='waiting_for_predecessor_studies_and_external';atomic(status,state)
 while any(completed_gate('runs/eval/live_pressure_vs_'+name,True) is None for name in ('parent','floor')) or not read('runs/pipeline/live_pressure500_external_launch.json').get('finished'):time.sleep(5)
 previous=read('runs/eval/live_pressure_500_vs_foulplay_400.json')
 if previous.get('external_better_than_foulplay_gate_pass') and all(completed_gate('runs/eval/live_pressure_vs_'+name,True) is True for name in ('parent','floor')):
  state.update(stage='existing_candidate_satisfied_target_review_required',finished=True,no_strength_games_started=True);atomic(status,state);return
 if prerequisites(pre) is not True:raise RuntimeError('Correctness changed while waiting')
 if any((ROOT/t['screen']).exists() for t in pre['trials']):raise RuntimeError('Existing screen must be reviewed rather than restarted')
 env={**os.environ,'PYTHONPATH':str(ROOT)};children=[];os.nice(10)
 for trial in pre['trials']:
  command=[sys.executable,'-u','scripts/evaluate_damage_search_v28.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
  with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_damage_search_study_v28.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_damage_search_v28.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid});state['stage']='running_fixed_screens_and_extensions';atomic(status,state)
 for screen,extension in children:
  if screen.wait() or extension.wait():raise RuntimeError('Study process failed; preserve journal and review')
 state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
