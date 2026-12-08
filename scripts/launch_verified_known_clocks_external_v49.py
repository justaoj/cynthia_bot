"""No external400 before both strict full internal gates; no promotion here."""
import fcntl,hashlib,os,socket,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.internal_review_v49 import read,wait_full_gates
from scripts.launch_known_clocks_studies_v49 import prerequisites
ROOT=Path(__file__).resolve().parents[1]

def main():
 status=ROOT/'runs/pipeline/known_clocks_external_launch_v49.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);pre=read('runs/pipeline/known_clocks_trials_v49.json');output=pre['external']['output'];state={'stage':'waiting_for_both_full_internal_gates','finished':False,'release_promotion_gate':False,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
 while not read('runs/pipeline/known_clocks_studies_v49.json').get('jobs'):
  study=read('runs/pipeline/known_clocks_studies_v49.json')
  if study.get('finished') and study.get('no_strength_games_started'):
   state.update(finished=True,stage='followup_not_started',no_external_games_started=True);atomic(status,state);return
  time.sleep(5)
 if not wait_full_gates('runs/eval/known_clocks',status,state):return
 if prerequisites(pre) is not True:raise RuntimeError('Current correctness prerequisites failed')
 while not read('runs/pipeline/cached_pp_external_launch_v41.json').get('finished'):time.sleep(5)
 if (ROOT/output).exists():raise RuntimeError('Existing external result must be reviewed')
 for port in range(8200,8204):
  with socket.socket() as check:check.bind(('127.0.0.1',port))
 command=[sys.executable,'-u','scripts/benchmark_known_clocks_parallel_v49.py','--games','400','--partitions','4','--pair-offset','6600','--purpose','final-demo','--base-port','8200','--policy','knownclocks','--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','1000','--worlds','4','--choice','argmax','--max-seconds','14400','--output',output]
 state.update(stage='running_external_400',command=command,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));atomic(status,state);env={**os.environ,'PYTHONPATH':str(ROOT)}
 with (ROOT/'runs/eval/known_clocks_500_vs_foulplay_400.log').open('a') as log:
  benchmark=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  while not (ROOT/output).with_suffix('').joinpath('settings.json').exists():
   if benchmark.poll() is not None:raise RuntimeError('Benchmark failed to start')
   time.sleep(.2)
  with (ROOT/'runs/eval/known_clocks_500_vs_foulplay_400.supervisor.log').open('a') as supervision:
   supervisor=subprocess.Popen([sys.executable,'-u','scripts/supervise_known_clocks_v49.py','--output',output],cwd=ROOT,env=env,stdout=supervision,stderr=subprocess.STDOUT);state.update(benchmark_pid=benchmark.pid,supervisor_pid=supervisor.pid);atomic(status,state);state['benchmark_exit_code']=benchmark.wait();state['supervisor_exit_code']=supervisor.wait()
 result=read(output);state.update(stage='finished_external_400',finished=True,games=result.get('games'),score=result.get('score'),ci95_paired=result.get('ci95_paired'),external_score_gate=result.get('external_better_than_foulplay_gate_pass',False),release_promotion_gate=False);atomic(status,state)

if __name__=='__main__':main()
