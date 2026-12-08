"""Fixed400 paired500ms external confirmation, at most3 concurrent games."""
import argparse,fcntl,json,os,subprocess,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,NATIVE_SHA,digest,core_limit
from cynthia.eval.statistics import paired_interval,wilson
from cynthia.eval.compute import allocation_report
from scripts.benchmark_snow_child_v134 import read_lines
PYTHON=str(ROOT/'.venv/bin/python3')

def summarize(out,config,parts):
 rows=[];pairs={};own_errors=[];opponent_failures=[];compute=True;source_ok=all(digest(ROOT/p)==h for p,h in config['sources'].items());decisions=[];owncrashes=own_timeouts=choice_errors=0
 for i,part in enumerate(parts):
  folder=out/f'part_{i}';r=json.loads((folder/'report.json').read_text()) if (folder/'report.json').exists() else {};schedules=read_lines(folder/'schedule.jsonl');by={s['room']:s for s in schedules}
  for raw in r.get('results',[]):
   s=by[raw['battle_id']];row={**raw,'part':i,'pair':s['pair'],'swap':s['swapped'],'fixture':s};rows.append(row);pairs.setdefault(s['pair'],[]).append(row)
   ident=raw.get('native_identity',{});assert ident.get('assistant')==config['candidate'] and ident.get('binary_sha256')==NATIVE_SHA and ident.get('checkpoint_sha256')==config['sources'][config['checkpoint']]
  events=read_lines(folder/'decision_events.jsonl');choice_errors+=sum(e['event']=='choice_error' and e.get('player')=='cynthiademo' for e in events)
  decisions.extend(e['seconds'] for e in events if e['event']=='choice' and e['player']=='cynthiademo')
  compute &= r.get('equal_compute_verified',False);source_ok &= r.get('source_unchanged',False)
  for attempt in sorted(folder.glob('attempt_*.json')):
   trial=json.loads(attempt.read_text())
   if trial.get('opponent_failure'):opponent_failures.append(trial)
   elif trial.get('failure'):own_errors.append(trial);owncrashes+=int(trial['failure']['type']!='TimeoutError');own_timeouts+=int(trial['failure']['type']=='TimeoutError')
 wins=sum(r['result']=='win' for r in rows);losses=sum(r['result']=='loss' for r in rows);ties=sum(r['result']=='tie' for r in rows);scores=[]
 assert len({(r['pair'],r['swap']) for r in rows})==len(rows)
 for pair,rr in sorted(pairs.items()):
  if len(rr)!=2:continue
  assert {r['swap'] for r in rr}=={False,True} and rr[0]['fixture']['team_hashes']==rr[1]['fixture']['team_hashes'] and rr[0]['fixture']['battle_seed']==rr[1]['fixture']['battle_seed'];scores.append(sum({'win':1.,'tie':.5,'loss':0.}[r['result']] for r in rr)/2)
 operations={'crashes':owncrashes,'game_timeouts':own_timeouts,'decision_timeouts':sum(r['decision_timeouts'] for r in rows),'budget_overruns':sum(r['budget_overruns'] for r in rows),'choice_errors':choice_errors}
 complete=len(rows)==400 and len(scores)==200 and all(p['complete'] for p in parts);score=(wins+.5*ties)/len(rows) if rows else None;ci=paired_interval(scores)
 return {'finished':True,'complete':complete,'candidate':config['candidate'],'opponent':'Foul Play, unmodified executable; no files or Git metadata accessed','games':len(rows),'wins':wins,'losses':losses,'ties':ties,'score':score,'ci95_paired':ci,'ci95_wilson':wilson(wins,losses,ties),'operations':operations,'opponent_failures':opponent_failures,'equal_compute_verified':compute,'source_unchanged':source_ok,'target_gate_pass':bool(complete and score>=.55 and ci[0]>.5 and not any(operations.values()) and compute and source_ok),'average_turns':sum(r['turns'] for r in rows)/len(rows) if rows else None,'average_decision_seconds':sum(decisions)/len(decisions) if decisions else None,'settings':config,'parts':parts,'results':rows}

def run(candidate,checkpoint,proof,output,offset):
 out=ROOT/output;out.mkdir(parents=True,exist_ok=True);lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (out/'report.json').exists() and (out/'verification.json').exists():return json.loads((out/'report.json').read_text())
 qualified=json.loads((ROOT/proof).read_text());assert qualified['verified'] and qualified['internal_gate_pass'] and qualified['compute_verified']
 internal_path=ROOT/str(Path(proof).with_name(Path(proof).name.replace('.verification.json','.json')));internal=json.loads(internal_path.read_text());assert digest(internal_path)==qualified['report_sha256'] and internal['candidate']==candidate and internal['settings']['budget_ms']==500 and internal['settings']['checkpoint']==checkpoint
 assert all(digest(ROOT/p)==h for p,h in internal['settings']['source_hashes'].items()),'Candidate changed after500ms qualification'
 cores,cap=core_limit();assert cap==3
 sources=list((ROOT/'cynthia').rglob('*.py'))+[Path(__file__),ROOT/'scripts/benchmark_native_helper_child.py',ROOT/'scripts/benchmark_snow_child_v134.py',ROOT/'scripts/paired_server_hook.cjs',ROOT/'scripts/paired_server_hook_offset.cjs',ROOT/'scripts/register_offset_hook.cjs',ROOT/checkpoint]
 config={'candidate':candidate,'checkpoint':checkpoint,'qualification_proof':proof,'games':400,'parallel_games':3,'performance_cores':cores,'budget_ms':500,'worlds':4,'native_threads_each':1,'decision_workers_each':1,'partition_games':[134,134,132],'pair_offset':offset,'sources':{str(p.relative_to(ROOT)):digest(p) for p in sources},'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 settings=out/'settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert old==config
 else:atomic(settings,config)
 def child(i):
  folder=out/f'part_{i}';folder.mkdir(parents=True,exist_ok=True);n=config['partition_games'][i];start=offset+sum(config['partition_games'][:i])//2
  env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper() and k!='CYNTHIA_PS_USERNAME'};env.update(PYTHONPATH=str(ROOT/NATIVE)+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CYNTHIA_EVAL_HELPER=candidate,CYNTHIA_HELPER_SPRT_PROOF=proof)
  for _ in range(3):
   path=folder/'report.json'
   if path.exists():
    previous=json.loads(path.read_text())
    if previous['games']==n and not previous.get('failure'):return {'complete':True,'games':n}
   attempt=1+len(list(folder.glob('attempt_*.json')))
   args=[PYTHON,'-u','-m','scripts.benchmark_native_helper_child','--games',str(n),'--pair-offset',str(start),'--port',str(8460+i),'--budget-ms','500','--deadline-ms','1000','--worlds','4','--choice','argmax','--policy','supported','--checkpoint',checkpoint,'--native-target',NATIVE,'--opponent-search-ms','250','--challenge-cooldown','0','--max-seconds','21600','--output',str(folder)]
   with (folder/f'run_{attempt}.log').open('w') as log:code=subprocess.run(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
   r=json.loads(path.read_text()) if path.exists() else {'failure':{'type':'StartupError','message':'No child report'},'games':0};failure=r.get('failure');opponent_failure=bool(failure and 'External opponent exited' in failure.get('message','') and r.get('exit_codes_before_cleanup',{}).get('candidate') is None)
   atomic(folder/f'attempt_{attempt}.json',{'attempt':attempt,'failure':failure,'opponent_failure':opponent_failure,'exit_code':code,'games':r['games'],'report':r})
   if not failure:return {'complete':r['games']==n,'games':r['games']}
   if not opponent_failure:return {'complete':False,'games':r['games']}
  return {'complete':False,'games':r['games'],'opponent_retries_exhausted':True}
 with ThreadPoolExecutor(max_workers=3) as pool:parts=list(pool.map(child,range(3)))
 report=summarize(out,config,parts);atomic(out/'report.json',report)
 # One independent full-cohort raw score/CI/actual opponent-allocation review.
 raw=[];pair={};allocation=[]
 for i in range(3):
  folder=out/f'part_{i}';schedule={s['room']:s for s in read_lines(folder/'schedule.jsonl')};by={}
  for p in sorted(folder.glob('client_attempt_*.jsonl')):
   for r in read_lines(p):by[r['battle_id']]=r
  for room,r in by.items():
   if room in schedule:raw.append(r);pair.setdefault(schedule[room]['pair'],[]).append({'win':1.,'tie':.5,'loss':0.}[r['result']])
  allocation.append(allocation_report(sorted(folder.glob('foulplay_attempt_*.log')),500))
 w=sum(r['result']=='win' for r in raw);l=sum(r['result']=='loss' for r in raw);t=sum(r['result']=='tie' for r in raw);assert (w,l,t,len(raw))==(report['wins'],report['losses'],report['ties'],report['games']);assert wilson(w,l,t)==report['ci95_wilson'];assert paired_interval([sum(v)/2 for k,v in sorted(pair.items()) if len(v)==2])==report['ci95_paired'];assert all(a['passed'] for a in allocation)==report['equal_compute_verified']
 atomic(out/'verification.json',{'verified':True,'report_sha256':digest(out/'report.json'),'games':len(raw),'score':report['score'],'ci95_paired':report['ci95_paired'],'actual_opponent_allocations':allocation,'target_gate_pass':report['target_gate_pass'],'compute_verified':report['equal_compute_verified']});return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--checkpoint',required=True);p.add_argument('--sprt-proof',required=True);p.add_argument('--output',required=True);p.add_argument('--pair-offset',type=int,required=True);a=p.parse_args();r=run(a.candidate,a.checkpoint,a.sprt_proof,a.output,a.pair_offset);print(json.dumps({k:v for k,v in r.items() if k not in ('settings','results','parts','opponent_failures')}),flush=True)
if __name__=='__main__':main()
