"""Validate actual unselected PP tracker against every strict replay,unchanged checks."""
import json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/conditional_recovery_replays_v50.json';state={'finished':False,'runtime_unselected':True,'reports':[]};env={**os.environ,'PYTHONPATH':str(ROOT)}
 state['stage']='waiting_for_calibration_and_replay_slots';atomic(status,state)
 while True:
  p=ROOT/'runs/engine/conditional_recovery_calibration_v48b/report.json'
  r=json.loads(p.read_text()) if p.exists() else {}
  if r and not r.get('gate_pass'):
   state.update(finished=True,stage='calibration_failed_no_replays_started');atomic(status,state);return
  previous=ROOT/'runs/pipeline/known_clocks_replays_v47.json'
  slots=json.loads(previous.read_text()) if previous.exists() else {}
  if r.get('gate_pass') and slots.get('finished'):break
  time.sleep(5)
 for label,directory,n in [('refresh','runs/reconstructed_refresh_20261207',3256),('original','runs/reconstructed_strict',3499),('previous_new','runs/reconstructed_new',24898)]:
  state['stage']=label;atomic(status,state);out=f'runs/tracker/conditional_recovery_v50_{label}.json'
  with (ROOT/out).with_suffix('.log').open('a') as log:subprocess.run([sys.executable,'-u','-m','scripts.validate_conditional_recovery_v50','--reconstructed',directory,'--expected-battles',str(n),'--output',out,'--workers','4'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  r=json.loads((ROOT/out).read_text());state['reports'].append(out)
  if not r['passed']:state.update(finished=True,stage='failed_'+label);atomic(status,state);return
 state.update(finished=True,stage='all_replays_complete_independent_review_required');atomic(status,state)
if __name__=='__main__':main()
