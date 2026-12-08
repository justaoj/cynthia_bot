"""Resume only missing fixtures from independently verified user-pause journals."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.internal_review_v33 import read,verify,completed_gate
from cynthia.eval.borrowed_tracker_gate_v32 import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/borrowed_damage_studies_v33.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 checkpoint=read('runs/pipeline/paused_checkpoint_v43.json');proof=read('runs/pipeline/resume_verification_v44.json');assert proof['verified'] and proof['only_fresh_processes_on_resume'] and tracker_gate_passes()
 assert proof['paused_checkpoint_sha256']==hashlib.sha256((ROOT/'runs/pipeline/paused_checkpoint_v43.json').read_bytes()).hexdigest()
 pre=read('runs/pipeline/borrowed_damage_trials_v33.json');assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in pre['precommitted_runtime_and_controller_hashes'].items())
 for path,data in checkpoint['completed_files'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==data['sha256']
 state={'stage':'resuming_verified_full_extensions','finished':False,'paused_by_user':False,'no_promotion':True,'precommit':pre,'resume_checkpoint':'runs/pipeline/paused_checkpoint_v43.json','resume_verification':'runs/pipeline/resume_verification_v44.json','resume_wrapper_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'retained_counts':proof['completed_game_counts'],'jobs':[]};atomic(status,state)
 env={**os.environ,'PYTHONPATH':str(ROOT)};children=[];os.nice(10)
 for trial in pre['trials']:
  verify(read(trial['screen']),100,True)
  command=[sys.executable,'-u','scripts/extend_borrowed_damage_study_v33.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_borrowed_damage_v33.py']
  with (ROOT/trial['full']).with_suffix('.resume_v44.log').open('a') as log:child=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  children.append(child);state['jobs'].append({'trial':trial,'extension_pid':child.pid,'command':command});atomic(status,state)
 codes=[p.wait() for p in children]
 if any(codes):
  state.update(stage='resume_process_failed_review_required',exit_codes=codes,finished=False);atomic(status,state);raise RuntimeError('Preserve journals and inspect failed extension;no synthetic result')
 outcomes=[completed_gate('runs/eval/borrowed_damage_vs_'+name,True) for name in ('parent','floor')];assert all(x is not None for x in outcomes)
 state.update(stage='finished_studies_review_required',finished=True,full_gate_results=outcomes,exit_codes=codes);atomic(status,state)
if __name__=='__main__':main()
