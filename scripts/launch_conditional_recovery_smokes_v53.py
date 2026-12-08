"""Run matched corrected-input transport only after all replay checks pass."""
import hashlib,json,os,socket,subprocess,sys,time
from pathlib import Path
from cynthia.eval.conditional_recovery_gate_v53 import tracker_gate_passes
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
def main():
 status=ROOT/'runs/pipeline/conditional_recovery_smokes_v53.json';state={'finished':False,'stage':'waiting_for_corrected_tracker','no_strength_games':True};atomic(status,state)
 while not tracker_gate_passes():time.sleep(5)
 pre=json.loads((ROOT/'runs/pipeline/conditional_recovery_trials_v53.json').read_text());env={**os.environ,'PYTHONPATH':str(ROOT)};jobs=[]
 for trial,out in zip(pre['trials'],pre['internal_smokes']):
  assert not (ROOT/out).exists()
  cmd=[sys.executable,'-u','scripts/evaluate_conditional_recovery_v53.py','--one',trial['one'],'--two',trial['two'],'--games','2','--workers','1','--output',out]
  with (ROOT/out).with_suffix('.log').open('a') as log:subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  r=json.loads((ROOT/out).read_text());assert r['games']==2 and r['crashes']==r['timeouts']==0 and r['source_unchanged'] and r['equal_compute']
  jobs.append(out)
 for port in [8210]:
  with socket.socket() as check:check.bind(('127.0.0.1',port))
 out=pre['external_smoke'];assert not (ROOT/out).exists()
 cmd=[sys.executable,'-u','scripts/benchmark_conditional_recovery_parallel_v53.py','--games','2','--partitions','1','--pair-offset','7800','--purpose','smoke','--base-port','8210','--policy','conditionalrecovery','--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','1000','--worlds','4','--choice','argmax','--max-seconds','3600','--output',out]
 with (ROOT/out).with_suffix('.log').open('a') as log:subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
 state.update(finished=True,stage='transport_complete_independent_review_required',reports=jobs+[out]);atomic(status,state)
if __name__=='__main__':main()
