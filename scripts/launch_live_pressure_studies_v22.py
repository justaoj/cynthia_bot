"""Run fresh mechanics trials in empty slots after explicit user resume."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
from scripts.internal_review_v21 import read,unchanged,completed_gate,verify
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/live_pressure_studies_v17.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 pre=read('runs/pipeline/live_pressure_strength_trials_v22.json');state={'stage':'waiting_for_correctness_and_finished_slots','finished':False,'no_promotion':True,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
 for path in pre['correctness']:
  r=read(path)
  if not r.get('gate_pass') or not unchanged(r):raise RuntimeError('Correctness prerequisite failed: '+path)
 if not tracker_gate_passes():raise RuntimeError('Current tracker prerequisite failed')
 smoke=read(pre['transport_smoke'])
 if smoke.get('games')!=2 or smoke['crashes'] or smoke['timeouts'] or not unchanged(smoke) or not smoke['equal_compute']:raise RuntimeError('Transport prerequisite failed')
 env={**os.environ,'PYTHONPATH':str(ROOT)};children=[];resources=[None,None]
 for index,(trial,resource) in enumerate(zip(pre['trials'],resources)):
  while resource is not None and completed_gate(resource) is None:
   if index and completed_gate('runs/eval/live_pressure_vs_parent',True) is False:
    for screen,extension in children:
     if screen.wait() or extension.wait():raise RuntimeError('Isolated study process failed')
    state.update(stage='rejected_isolated_gate_no_unstarted_followups',finished=True,unstarted_followups=[trial['name']]);atomic(status,state);return
   state['stage']='running_isolated_waiting_for_incumbent_slots' if index else 'waiting_for_isolated_slots';atomic(status,state);time.sleep(5)
  if index and completed_gate('runs/eval/live_pressure_vs_parent',True) is False:
   for screen,extension in children:
    if screen.wait() or extension.wait():raise RuntimeError('Isolated study process failed')
   state.update(stage='rejected_isolated_gate_no_unstarted_followups',finished=True,unstarted_followups=[trial['name']]);atomic(status,state);return
  if (ROOT/trial['screen']).exists():raise RuntimeError('Screen exists; review instead of duplicating')
  os.nice(10 if index==0 else 0)
  command=[sys.executable,'-u','scripts/evaluate_live_pressure_v17.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
  with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_live_pressure_study_v17.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_live_pressure_v17.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid});state['stage']='running_preregistered_screens_and_extensions';atomic(status,state)
 for screen,extension in children:
  if screen.wait() or extension.wait():raise RuntimeError('Paired study process failed')
 state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)
if __name__=='__main__':main()
