"""Fifty local games using Showdown's actual rated-singles wall-clock timer."""
import argparse,asyncio,fcntl,json,os,socket,subprocess,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from scripts.benchmark_snow_child_v134 import wait_user,stop,read_lines
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,NATIVE_SHA,digest,core_limit
from cynthia.eval.statistics import wilson,paired_interval
PYTHON=str(ROOT/'.venv/bin/python3')
SOURCES=['scripts/verify_ladder_timer.py','scripts/timer_audit_hook.cjs','scripts/register_timer_hook.cjs','cynthia/client/ladder_main.py','cynthia/client/ladder_executor.py','cynthia/client/ladder_initializer.py','cynthia/engine/ladder_clock.py','cynthia/engine/ladder_time.py','cynthia/client/snow_main_v134.py','cynthia/client/main.py','cynthia/client/ladder_gate.py','cynthia/engine/snow_state_v130.py','cynthia/engine/floor.py']
def rows(out):
 return {r['battle_id']:r for p in sorted(out.glob('candidate_*.jsonl')) if not p.name.endswith('.decisions.jsonl') for r in read_lines(p)}
def run_part(part,games,pair_offset,port):
 part.mkdir(parents=True,exist_ok=True);complete=rows(part);schedule=read_lines(part/'schedule.jsonl');prefix=[]
 for r in schedule:
  if r['index']!=len(prefix) or r['room'] not in complete:break
  prefix.append(r)
 if len(prefix)!=len(schedule):
  (part/'schedule.jsonl').rename(part/f'interrupted_schedule_{time.time_ns()}.jsonl')
  (part/'schedule.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in prefix))
 remaining=games-len(prefix)
 if remaining==0:return {'part':str(part),'games':games,'finished':True}
 attempt=len(list(part.glob('candidate_*.log')))+1
 env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper() and k not in {'CYNTHIA_PS_USERNAME','SHOWDOWN_USERNAME','PS_USERNAME'}}
 env.update(PYTHONPATH=str(ROOT/NATIVE)+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CYNTHIA_EVAL_DIR=str(part),CYNTHIA_EVAL_GAME_LIMIT=str(games),CYNTHIA_EVAL_PAIR_OFFSET=str(pair_offset))
 uri=f'ws://127.0.0.1:{port}/showdown/websocket';server=control=candidate=None;failure=None
 handles=[(part/f'server_{attempt}.log').open('w'),(part/f'control_{attempt}.log').open('w'),(part/f'candidate_{attempt}.log').open('w')]
 common=['--uri',uri,'--games',str(remaining),'--native-target',NATIVE]
 ca=[PYTHON,'-u','-m','cynthia.client.ladder_main',*common,'--username','cynthia_time','--mode','challenge','--opponent','cynthia_control','--results',str(part/f'candidate_{attempt}.csv')]
 co=[PYTHON,'-u','-m','cynthia.client.main',*common,'--username','cynthia_control','--mode','accept','--results',str(part/f'control_{attempt}.csv')]
 try:
  with socket.socket() as sock:sock.bind(('127.0.0.1',port))
  server=subprocess.Popen(['node','pokemon-showdown','start','--skip-build','--no-security',str(port)],cwd=ROOT/'vendor/pokemon-showdown',env={**env,'NODE_OPTIONS':'--require '+str(ROOT/'scripts/register_timer_hook.cjs')},stdout=handles[0],stderr=subprocess.STDOUT)
  until=time.monotonic()+45
  while time.monotonic()<until:
   if server.poll() is not None:raise RuntimeError('Timer server exited')
   try:
    with socket.create_connection(('127.0.0.1',port),timeout=.2):break
   except OSError:time.sleep(.2)
  else:raise TimeoutError('Timer server startup')
  if 'Cynthia real timer audit enabled' not in (part/f'server_{attempt}.log').read_text():raise RuntimeError('Actual timer hook not installed')
  control=subprocess.Popen(co,cwd=ROOT,env=env,stdout=handles[1],stderr=subprocess.STDOUT)
  asyncio.run(wait_user(uri,control,target='cynthia_control'))
  candidate=subprocess.Popen(ca,cwd=ROOT,env=env,stdout=handles[2],stderr=subprocess.STDOUT)
  atomic(part/'job.json',{'server':server.pid,'control':control.pid,'candidate':candidate.pid,'attempt':attempt,'candidate_command':ca,'control_command':co})
  started=time.monotonic()
  while candidate.poll() is None:
   if server.poll() is not None:raise RuntimeError('Timer server exited during games')
   if control.poll() is not None and len(rows(part))<games:raise RuntimeError('Control exited before all games')
   atomic(part/'progress.json',{'games':len(rows(part)),'target':games,'attempt':attempt,'seconds':time.monotonic()-started})
   time.sleep(2)
  if candidate.returncode:raise RuntimeError('Ladder candidate process failed')
  if len(rows(part))!=games:raise RuntimeError('Candidate exited without all games')
 except Exception as e:failure={'type':type(e).__name__,'message':str(e)}
 finally:
  codes={k:p.poll() if p else None for k,p in [('candidate',candidate),('control',control),('server',server)]}
  for p in (candidate,control,server):stop(p)
  for f in handles:f.close()
 atomic(part/'progress.json',{'games':len(rows(part)),'target':games,'finished':len(rows(part))==games and not failure})
 result={'part':str(part),'games':len(rows(part)),'target':games,'finished':len(rows(part))==games and not failure,'failure':failure,'exit_codes_before_cleanup':codes};atomic(part/f'attempt_{attempt}.json',result);return result

def evaluate(out,settings,parts):
 allrows=[];events=[];traces=[];schedule=[];problems=[];pairs={}
 for i in range(3):
  p=out/f'part_{i}';rr=rows(p);ss=read_lines(p/'schedule.jsonl');ev=read_lines(p/'timer_events.jsonl');tt=[r for f in sorted(p.glob('candidate_*.decisions.jsonl')) for r in read_lines(f)]
  allrows.extend(rr.values());events.extend(ev);traces.extend(tt);schedule.extend(ss)
  by={(r['room'],r['rqid']):r for r in ev if r['event']=='choice' and r['player']=='cynthiatime'}
  for t in tt:
   key=(t['room'],t['rqid']);e=by.get(key)
   if e is None:problems.append({'unmatched_trace':key});continue
   if t.get('native_ms_requested',0)>t.get('ladder_cap_ms',0):problems.append({'native_cap':key})
   if t.get('ladder_total_ms',0)>t.get('ladder_cap_ms',0):problems.append({'worker_wall_cap':key})
   if t.get('ladder_deadline_remaining_ms') is not None and t['ladder_deadline_remaining_ms']<0:problems.append({'client_deadline':key})
   if t.get('ladder_cap_ms',0)>min(8000,80*e['bank_at_request']):problems.append({'bank_cap':key,'cap':t.get('ladder_cap_ms'),'server_bank':e['bank_at_request']})
  if len(tt)!=sum(r['decision_count'] for r in rr.values()):problems.append({'trace_count_part':i})
  for s in ss:
   if s['room'] in rr:pairs.setdefault(s['pair'],[]).append(rr[s['room']])
 wins=sum(r['result']=='win' for r in allrows);losses=sum(r['result']=='loss' for r in allrows);ties=sum(r['result']=='tie' for r in allrows)
 expiry=[e for e in events if e['event']=='timer_expiry' and e['player']=='cynthiatime'];timerloss=[e for e in events if e['event']=='forfeit' and e.get('timer_loss') and e['player']=='cynthiatime'];errors=[e for e in events if e['event']=='choice_error' and e['player']=='cynthiatime'];choices=[e for e in events if e['event']=='choice' and e['player']=='cynthiatime']
 timeouts=sum(r['decision_timeouts'] for r in allrows);overruns=sum(r['budget_overruns'] for r in allrows)
 identity_ok=all(r['native_identity']['binary_sha256']==NATIVE_SHA and r['policy_cpu_workers']==1 for r in allrows)
 source_ok=all(digest(ROOT/k)==v for k,v in settings['sources'].items())
 paired=[sum(1 if r['result']=='win' else .5 if r['result']=='tie' else 0 for r in rr)/2 for rr in pairs.values() if len(rr)==2]
 passed=len(allrows)==50 and len(schedule)==50 and len(paired)==25 and all(p['finished'] for p in parts) and not(expiry or timerloss or errors or timeouts or overruns or problems) and all(e['timer_active'] for e in choices) and identity_ok and source_ok
 return {'passed':passed,'opponent':'corrected Snow/ability floor at fixed500ms; local timer verification, unequal compute','games':len(allrows),'wins':wins,'losses':losses,'ties':ties,'score':(wins+.5*ties)/len(allrows) if allrows else None,'ci95_paired':paired_interval(paired),'ci95_wilson':wilson(wins,losses,ties),'candidate_timer_expiries':len(expiry),'candidate_timer_losses':len(timerloss),'candidate_choice_errors':len(errors),'candidate_decision_timeouts':timeouts,'candidate_budget_overruns':overruns,'all_choices_timer_active':all(e['timer_active'] for e in choices),'candidate_decisions':len(traces),'bank_allocation_problems':problems[:20],'identity_ok':identity_ok,'source_unchanged':source_ok,'parts':parts,'settings':settings}

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',default='runs/eval/ladder_timer_deadline_50');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
 lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (out/'report.json').exists() and json.loads((out/'report.json').read_text()).get('passed'):return
 from cynthia.eval.snow_gate_v133 import tracker_gate_passes
 assert tracker_gate_passes();cores,cap=core_limit();assert cap==3
 settings={'games':50,'parallel_games':3,'performance_cores':cores,'native_threads_per_side':1,'candidate':'LadderFloor8s8percent','control':'SnowAbilityDamageFloor500msK4','paired_offsets':[30100,30109,30117],'partition_games':[18,16,16],'sources':{s:digest(ROOT/s) for s in SOURCES},'native_sha256':NATIVE_SHA,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 if (out/'settings.json').exists():
  previous=json.loads((out/'settings.json').read_text());settings['code_version']=previous['code_version'];assert previous==settings
 else:atomic(out/'settings.json',settings)
 with ThreadPoolExecutor(max_workers=3) as pool:
  jobs=[pool.submit(run_part,out/f'part_{i}',n,o,8450+i) for i,(n,o) in enumerate(zip(settings['partition_games'],settings['paired_offsets']))]
  parts=[f.result() for f in as_completed(jobs)]
 report=evaluate(out,settings,parts);atomic(out/'report.json',report)
 # The single independent raw-results/CI/allocation recompute; no new games.
 check=evaluate(out,json.loads((out/'settings.json').read_text()),parts);assert check==report
 atomic(out/'verification.json',{'verified':True,'passed':report['passed'],'report_sha256':digest(out/'report.json'),'raw_recompute_count':1,'game_count':report['games'],'ci95_paired':report['ci95_paired'],'compute_allocation_verified':not report['bank_allocation_problems'] and report['identity_ok'],'parallel_games':3})
 print(json.dumps(report),flush=True)
 if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
