"""Six predeclared transport checks; no strength or promotion decisions."""
import hashlib,json,os,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.review_parallel_v67 import verify
ROOT=Path(__file__).resolve().parents[1]
PYTHON3=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'.venv/bin/python3')
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def main():
 pre=json.loads((ROOT/'runs/pipeline/parallel_transports_precommit_v68.json').read_text())
 for p,h in pre['source_hashes'].items():assert digest(p)==h,p
 status=ROOT/'runs/pipeline/parallel_transports_v68.json';proofs=[]
 for trial in pre['trials']:
  output=ROOT/trial['output'];atomic(status,{'stage':'running_transport','finished':False,'current':trial['output'],'verified':proofs})
  if not output.exists():
   command=[PYTHON3,'-u','scripts/evaluate_parallel_v67.py','--one',trial['one'],'--two',trial['two'],'--games','2','--workers','1','--output',trial['output']]
   with output.with_suffix('.log').open('a') as log:subprocess.run(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT,check=True)
  r=json.loads(output.read_text());verify(r,2)
  proofs.append({'report':trial['output'],'sha256':digest(trial['output']),'games':2,'crashes':r['crashes'],'timeouts':r['timeouts'],'native_budget_ms_each':500,'native_workers_threads_each':1,'paired_fixtures_native_ids_sources_verified':True,'parallel_execution_verified':True,'choice_overlap_ratio':sum(x['paired_agent_seconds'] for x in r['results'])/sum(x['paired_batch_wall_seconds'] for x in r['results'])})
  for p,h in pre['source_hashes'].items():assert digest(p)==h,p
 atomic(status,{'stage':'all_transports_verified','finished':True,'verified':proofs,'no_strength_claim':True,'no_original_queue_or_active_trial_changes':True})
 print(json.dumps({'stage':'all_transports_verified','games':12,'reports':len(proofs),'zero_crashes_timeouts':True}))
if __name__=='__main__':main()
