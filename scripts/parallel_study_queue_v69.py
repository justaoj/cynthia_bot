"""Fresh simultaneous cohorts; unchanged policies, controls and promotion gates.

Original preregistrations/results remain untouched. Only unstarted queued studies
may be explicitly superseded before this controller is launched.
"""
import argparse,fcntl,hashlib,importlib,json,os,socket,subprocess,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.review_parallel_v67 import verify
ROOT=Path(__file__).resolve().parents[1]
PYTHON3=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'.venv/bin/python3')
MANIFEST='runs/pipeline/parallel_queue_precommit_v69.json'
STATUS='runs/pipeline/parallel_queue_v69.json'
def read(p):
 try:return json.loads((ROOT/p).read_text())
 except FileNotFoundError:return {}
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def check_pins(pre):
 for p,h in pre['source_hashes'].items():assert digest(p)==h,('Frozen source changed',p)
def prerequisites(entry):
 old=read(entry['original_manifest'])
 assert importlib.import_module(entry['study_module']).prerequisites(old) is True
 for path in entry['parallel_transports']:verify(read(path),2)
 return True
def execute_trial(trial,check):
 """Read scores only after complete100/400; retain the exact screening prefix."""
 screen=ROOT/trial['screen'];full=ROOT/trial['full'];state=full.with_suffix('.extension_state.json')
 def run(output,n):
  check()
  if not output.exists():
   command=[PYTHON3,'-u','scripts/evaluate_parallel_v67.py','--one',trial['one'],'--two',trial['two'],'--games',str(n),'--workers','2','--output',str(output.relative_to(ROOT))]
   with output.with_suffix('.log').open('a') as log:subprocess.run(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT,check=True)
  r=read(output);verify(r,n);assert r['settings']['policies']==[trial['one'],trial['two']];return r
 atomic(state,{'stage':'screening','finished':False,'no_promotion':True})
 r=run(screen,100)
 if r['ci95_paired'][1]<.5:
  result={'stage':'dropped_clear_loser','finished':True,'result':str(screen.relative_to(ROOT)),'games':100,'promotion_gate_pass':False};atomic(state,result);return result
 encoded=screen.with_suffix('.games.jsonl').read_bytes();rows=[json.loads(line) for line in encoded.splitlines()]
 assert len(rows)==100 and {(r['seed'],r['swap']) for r in rows}=={(i,b) for i in range(50) for b in (False,True)}
 target=full.with_suffix('.games.jsonl')
 if target.exists():assert target.read_bytes()[:len(encoded)]==encoded,'Changed screen prefix'
 else:target.write_bytes(encoded)
 atomic(full.with_suffix('.extension.json'),{'screen':str(screen.relative_to(ROOT)),'retained_games':100,'journal_prefix_sha256':hashlib.sha256(encoded).hexdigest(),'source_hashes':{**r['source_hashes'],**r['adapter_source_hashes']}})
 atomic(state,{'stage':'extending_to_400','finished':False,'retained_games':100})
 r=run(full,400);assert target.read_bytes()[:len(encoded)]==encoded
 result={'stage':'finished','finished':True,'result':str(full.relative_to(ROOT)),'games':400,'promotion_gate_pass':verify(r,400)};atomic(state,result);return result

def both_full_gates(entry):
 outcomes=[]
 for trial in entry['trials']:
  state=read(Path(trial['full']).with_suffix('.extension_state.json'))
  if not state.get('finished'):return False
  r=read(state['result']);n=state['games'];passed=verify(r,n)
  if n==100:assert state['stage']=='dropped_clear_loser' and r['ci95_paired'][1]<.5
  outcomes.append(n==400 and passed)
 return outcomes==[True,True]

def start_external(entry,check):
 # This guard is deliberately inside the operation, even if its caller checked.
 assert both_full_gates(entry),'Both strict full400 internal gates are mandatory'
 check();prerequisites(entry)
 snapshot=Path(entry['external_runtime']);ext=entry['external'];output=ROOT/ext['output']
 head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=snapshot,text=True).strip();assert head==entry['external_runtime_commit']
 subprocess.run(['git','diff','--quiet','HEAD'],cwd=snapshot,check=True)
 if output.exists():return review_external(entry)
 assert not output.with_suffix('').exists(),'Existing partial external campaign requires explicit checkpoint review'
 for port in range(ext['base_port'],ext['base_port']+4):
  with socket.socket() as sock:sock.bind(('127.0.0.1',port))
 command=[PYTHON3,'-u',entry['benchmark_script'],'--games','400','--partitions','4','--pair-offset',str(ext['pairs'][0]),'--purpose','final-demo','--base-port',str(ext['base_port']),'--policy',entry['policy'],'--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','1000','--worlds',str(ext['worlds']),'--choice','argmax','--max-seconds','14400','--output',ext['output']]
 env={**os.environ,'PYTHONPATH':str(snapshot)}
 with output.with_suffix('.log').open('a') as log:
  benchmark=subprocess.Popen(command,cwd=snapshot,env=env,stdout=log,stderr=subprocess.STDOUT)
  while not output.with_suffix('').joinpath('settings.json').exists():
   assert benchmark.poll() is None,'External benchmark failed to start';time.sleep(.2)
  with output.with_suffix('.supervisor.log').open('a') as supervision:
   supervisor=subprocess.Popen([PYTHON3,'-u',entry['supervisor_script'],'--output',ext['output']],cwd=snapshot,env=env,stdout=supervision,stderr=subprocess.STDOUT)
   atomic(output.with_suffix('.processes.json'),{'benchmark_pid':benchmark.pid,'supervisor_pid':supervisor.pid,'runtime':str(snapshot),'fixed_commit':head,'command':command})
   assert benchmark.wait()==0,'Benchmark failed; preserve all evidence'
   assert supervisor.wait()==0,'Supervisor failed; preserve all evidence'
 return review_external(entry)
def review_external(entry):
 check=importlib.import_module(entry['external_review_module']).review
 proof=check(ROOT/entry['external']['output'],400,entry['external']['pairs'][0],True)
 atomic((ROOT/entry['external']['output']).with_suffix('.verification_v69.json'),proof)
 return proof['external_score_gate']

def predecessor_goal_reached():
 r=read('runs/eval/cached_pp_500_vs_foulplay_400.json')
 if not r.get('external_better_than_foulplay_gate_pass'):return False
 from scripts.internal_review_v41 import completed_gate
 assert all(completed_gate('runs/eval/cached_pp_vs_'+x,True) is True for x in ['parent','floor'])
 from scripts.review_cached_pp_external_v41 import review
 return review(ROOT/'runs/eval/cached_pp_500_vs_foulplay_400.json',400,5800,True)['external_score_gate']

def main():
 p=argparse.ArgumentParser();p.add_argument('--manifest-sha',required=True);a=p.parse_args();assert digest(MANIFEST)==a.manifest_sha
 pre=read(MANIFEST);check=lambda:check_pins(pre);check()
 status=ROOT/STATUS;lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 migration=read('runs/pipeline/parallel_queue_migration_v69.json');assert migration.get('original_unstarted_roots_stopped') and migration.get('no_completed_strength_data_discarded') and migration['new_manifest_sha256']==a.manifest_sha
 state=read(STATUS) or {'finished':False,'families':{},'no_automatic_promotion':True,'native_damage_gate':'FAILED','manifest_sha256':a.manifest_sha}
 assert state['manifest_sha256']==a.manifest_sha
 state['stage']='waiting_for_original_PP_and_external';atomic(status,state)
 while not all(read('runs/pipeline/'+n+'.json').get('finished') for n in ['cached_pp_studies_v41','cached_pp_external_launch_v41']):check();time.sleep(5)
 if predecessor_goal_reached():state.update(stage='predecessor_satisfied_target',finished=True,no_new_strength_games_started=True);atomic(status,state);return
 for entry in pre['families']:
  check();prerequisites(entry);name=entry['name'];family=state['families'].setdefault(name,{})
  if family.get('finished'):
   actual_internal=both_full_gates(entry);assert actual_internal==family['both_full_internal_gates']
   if actual_internal:assert review_external(entry)==family['qualified_external_goal']
   if family.get('qualified_external_goal'):break
   continue
  family.update(stage='running_fresh_screens_extensions',finished=False);state.update(stage='running_family',current_family=name);atomic(status,state)
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda t:execute_trial(t,check),entry['trials']))
  family['internal_results']=results;family['both_full_internal_gates']=both_full_gates(entry)
  if family['both_full_internal_gates']:
   family['stage']='running_qualified_external_400';atomic(status,state)
   family['qualified_external_goal']=start_external(entry,check)
  else:family.update(stage='rejected_internal_full_gate',no_external_games_started=True,qualified_external_goal=False)
  family['finished']=True;atomic(status,state)
  if family['qualified_external_goal']:break
 state.update(stage='finished_current_queue',finished=True);atomic(status,state)
if __name__=='__main__':main()
