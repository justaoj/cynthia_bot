"""Bounded, checkpointed full old/new replay audits before new runtime use."""
import fcntl,json,os,subprocess,sys
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
COHORTS=[('refresh',3256,'runs/reconstructed_refresh_20261207'),('original',3499,'runs/reconstructed_strict'),('previous_new',24898,'runs/reconstructed_new')]

def main():
 status=ROOT/'runs/pipeline/borrowed_tracker_audits_v32.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);state={'stage':'running_corrected_runtime_audits','finished':False,'runtime_tracker':'BorrowedMovesTracker','cohorts':COHORTS,'no_promotion':True};atomic(status,state)
 # One audit lane keeps active fixed comparisons isolated from heavy extra load.
 os.nice(15)
 for name,n,folder in COHORTS:
  if len(list((ROOT/folder).glob('*.json.gz')))!=n:raise RuntimeError('Unexpected cohort size: '+name)
  output='runs/tracker/borrowed_v32_'+name+'.json';state['current_cohort']=name;atomic(status,state)
  with (ROOT/output).with_suffix('.log').open('a') as log:p=subprocess.run([sys.executable,'-u','scripts/validate_borrowed_tracker_v32.py','--reconstructed',folder,'--expected-battles',str(n),'--workers','1','--resume','--output',output],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT)
  r=json.loads((ROOT/output).read_text());state.setdefault('reports',[]).append({'output':output,'exit_code':p.returncode,'passed':r.get('passed'),'mismatches':r.get('mismatches'),'battles':r.get('battles')});atomic(status,state)
  if p.returncode or not r.get('passed') or not r.get('source_unchanged'):state.update(stage='failed_corrected_tracker_gate',finished=True);atomic(status,state);return
 state.update(stage='completed_all_corrected_cohorts_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
