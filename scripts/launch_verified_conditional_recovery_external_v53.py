"""No external400 before both strict full internal gates; no promotion here."""
import fcntl,hashlib,os,socket,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.internal_review_v53 import read,wait_full_gates
from scripts.launch_conditional_recovery_studies_v53 import prerequisites
ROOT=Path(__file__).resolve().parents[1]

def main():
 status=ROOT/'runs/pipeline/conditional_recovery_external_launch_v53.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);pre=read('runs/pipeline/conditional_recovery_trials_v53.json');output=pre['external']['output'];state={'stage':'waiting_for_both_full_internal_gates','finished':False,'release_promotion_gate':False,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
 while not read('runs/pipeline/conditional_recovery_studies_v53.json').get('jobs'):
  study=read('runs/pipeline/conditional_recovery_studies_v53.json')
  if study.get('finished') and study.get('no_strength_games_started'):
   state.update(finished=True,stage='followup_not_started',no_external_games_started=True);atomic(status,state);return
  time.sleep(5)
 if not wait_full_gates('runs/eval/conditional_recovery',status,state):return
 if prerequisites(pre) is not True:raise RuntimeError('Current correctness prerequisites failed')
 while not read('runs/pipeline/known_clocks_external_launch_v49.json').get('finished'):time.sleep(5)
 if (ROOT/output).exists():raise RuntimeError('Existing external result must be reviewed')
 for port in range(8220,8224):
  with socket.socket() as check:check.bind(('127.0.0.1',port))
 command=[sys.executable,'-u','scripts/benchmark_conditional_recovery_parallel_v53.py','--games','400','--partitions','4','--pair-offset','7400','--purpose','final-demo','--base-port','8220','--policy','conditionalrecovery','--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','1000','--worlds','4','--choice','argmax','--max-seconds','14400','--output',output]
 state.update(stage='running_external_400',command=command,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));atomic(status,state);env={**os.environ,'PYTHONPATH':str(ROOT)}
 with (ROOT/'runs/eval/conditional_recovery_500_vs_foulplay_400.log').open('a') as log:
  benchmark=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  while not (ROOT/output).with_suffix('').joinpath('settings.json').exists():
   if benchmark.poll() is not None:raise RuntimeError('Benchmark failed to start')
   time.sleep(.2)
  with (ROOT/'runs/eval/conditional_recovery_500_vs_foulplay_400.supervisor.log').open('a') as supervision:
   supervisor=subprocess.Popen([sys.executable,'-u','scripts/supervise_conditional_recovery_v53.py','--output',output],cwd=ROOT,env=env,stdout=supervision,stderr=subprocess.STDOUT);state.update(benchmark_pid=benchmark.pid,supervisor_pid=supervisor.pid);atomic(status,state);state['benchmark_exit_code']=benchmark.wait();state['supervisor_exit_code']=supervisor.wait()
 result=read(output);state.update(stage='finished_external_400',finished=True,games=result.get('games'),score=result.get('score'),ci95_paired=result.get('ci95_paired'),external_score_gate=result.get('external_better_than_foulplay_gate_pass',False),release_promotion_gate=False);atomic(status,state)

if __name__=='__main__':main()
