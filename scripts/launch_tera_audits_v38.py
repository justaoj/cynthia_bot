"""Checkpointed preregistered diagnostic sequence; no strength or promotion."""
import json,os,subprocess,sys
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/tera_audits_v38.json';state={'finished':False,'no_strength_or_promotion':True};env={**os.environ,'PYTHONPATH':str(ROOT)}
 stages=[('random_calibration',530100,'scripts.audit_tera_episodes_v37','tera_episodes_random_calibration_v37',None),('targeted_calibration',480100,'scripts.audit_tera_stratified_v38','tera_episodes_targeted_calibration_v38',None),('random_holdout',538100,'scripts.audit_tera_episodes_v37','tera_episodes_random_holdout_v37','tera_episodes_random_calibration_v37'),('targeted_holdout',500100,'scripts.audit_tera_stratified_v38','tera_episodes_targeted_holdout_v38','tera_episodes_targeted_calibration_v38')]
 for label,seed,module,out,cal in stages:
  state['stage']=label;atomic(status,state);args=[sys.executable,'-u','-m',module,'--start-seed',str(seed),'--output','runs/engine/'+out]
  if label.startswith('random'):args+=['--decisions','100000','--minimum-refutations','0']
  if cal:args+=['--calibration','runs/engine/'+cal]
  path=ROOT/'runs/engine'/out/'report.json'
  if not path.exists() or 'runtime_tracker' not in json.loads(path.read_text()):
   with (ROOT/'runs/engine'/f'{out}.log').open('a') as log:subprocess.run(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  r=json.loads(path.read_text())
  if not r['gate_pass'] or not r['source_unchanged']:
   state.update(finished=True,stage='failed_'+label,report=str(path.relative_to(ROOT)));atomic(status,state);return
  state.setdefault('completed',[]).append(str(path.relative_to(ROOT)));atomic(status,state)
 state.update(finished=True,stage='all_diagnostics_complete_independent_review_required');atomic(status,state)
if __name__=='__main__':main()
