"""Resumable100-game dedicated-account ladder run after local timing safety."""
import argparse,fcntl,json,os,subprocess,time
from pathlib import Path
from cynthia.eval.gate import approved
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,digest
from cynthia.eval.statistics import wilson
from scripts.benchmark_snow_child_v134 import read_lines
PYTHON=str(ROOT/'.venv/bin/python3')

def run(output):
 if not approved():raise RuntimeError('Real50-game timer safety gate is not approved')
 if not all(os.environ.get(k) for k in ('CYNTHIA_PS_USERNAME','CYNTHIA_PS_PASSWORD')):raise RuntimeError('Dedicated credentials missing')
 from cynthia.client.snow_main_v134 import userid,PUBLIC
 if userid(os.environ['CYNTHIA_PS_USERNAME'])==userid(os.environ.get('CYNTHIA_PS_PROHIBITED_USERID','')) !='':raise ValueError('Prohibited account')
 out=ROOT/output;out.mkdir(parents=True,exist_ok=True);lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (out/'report.json').exists() and json.loads((out/'report.json').read_text()).get('complete'):return json.loads((out/'report.json').read_text())
 paths=[p for p in (ROOT/'cynthia').rglob('*.py')]+[Path(__file__)]
 config={'games':100,'account':os.environ['CYNTHIA_PS_USERNAME'],'format':'gen9randombattle','profile':'corrected floor min8s/8percent own bank; close-gap extension','uri':PUBLIC,'threads':1,'decision_workers':1,'sources':{str(p.relative_to(ROOT)):digest(p) for p in paths},'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 settings=out/'settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert old==config
 else:atomic(settings,config)
 def results():return {r['battle_id']:r for p in sorted(out.glob('client_*.jsonl')) if not p.name.endswith(('.ratings.jsonl','.decisions.jsonl')) for r in read_lines(p)}
 remaining=100-len(results());code=0;attempt=1+len(list(out.glob('client_*.log')))
 if remaining>0:
  args=[PYTHON,'-u','-m','cynthia.client.main','--uri',PUBLIC,'--mode','ladder','--games',str(remaining),'--time-control','ladder','--results',str(out/f'client_{attempt}.csv')]
  env={**os.environ,'PYTHONPATH':str(ROOT/NATIVE)+os.pathsep+str(ROOT),'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
  with (out/f'client_{attempt}.log').open('w') as log:
   proc=subprocess.Popen(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT);atomic(out/'job.json',{'pid':proc.pid,'attempt':attempt,'command':args})
   while proc.poll() is None:atomic(out/'progress.json',{'games':len(results()),'target':100,'active_pid':proc.pid,'finished':False});time.sleep(10)
   code=proc.returncode
 rr=list(results().values());ratings=[r for p in sorted(out.glob('client_*.ratings.jsonl')) for r in read_lines(p) if r.get('status')=='recorded'];ratings.sort(key=lambda r:r['at']);traces=[r for p in sorted(out.glob('client_*.decisions.jsonl')) for r in read_lines(p)]
 last_room=max(rr,key=lambda r:r['time'])['battle_id'] if rr else None;last_rating=next((r['rating_after'] for r in reversed(ratings) if r['room']==last_room),None)
 wins=sum(r['result']=='win' for r in rr);losses=sum(r['result']=='loss' for r in rr);ties=sum(r['result']=='tie' for r in rr);compute=all(r.get('native_ms_requested',0)<=r['ladder_cap_ms']<=min(8000,int(r['timer_bank_bound_seconds']*80)) for r in traces)
 record={'finished':True,'complete':len(rr)>=100 and code==0,'games':len(rr),'wins':wins,'losses':losses,'ties':ties,'score':(wins+.5*ties)/len(rr) if rr else None,'ci95_wilson':wilson(wins,losses,ties),'opponent':'public Gen9 Random Battle ladder opponents, uncontrolled human/bot population','pairing':'unpaired live matches; not an equal-compute Foul Play comparison','rating_source':'server-announced numeric Elo updates','initial_rating':ratings[0]['rating_before'] if ratings else None,'final_rating':last_rating,'best_known_rating':ratings[-1]['rating_after'] if ratings else None,'final_rating_recorded':last_rating is not None,'rating_updates':len(ratings),'operations':{'client_exit_code':code,'decision_timeouts':sum(r['decision_timeouts'] for r in rr),'budget_overruns':sum(r['budget_overruns'] for r in rr),'choice_retries':sum(r['choice_retries'] for r in rr)},'compute_profile_verified':compute,'source_unchanged':all(digest(ROOT/p)==h for p,h in config['sources'].items()),'settings':config,'results':rr,'ratings':ratings}
 atomic(out/'report.json',record)
 # One independent raw score/CI/variable-compute recompute for this ladder run.
 raw=list(results().values());w=sum(r['result']=='win' for r in raw);l=sum(r['result']=='loss' for r in raw);t=sum(r['result']=='tie' for r in raw);assert (w,l,t,len(raw))==(wins,losses,ties,len(rr)) and wilson(w,l,t)==record['ci95_wilson'];assert len(traces)==sum(r['decision_count'] for r in rr)
 assert all(r.get('native_ms_requested',0)<=r['ladder_cap_ms']<=min(8000,int(r['timer_bank_bound_seconds']*80)) for r in traces)
 atomic(out/'verification.json',{'verified':True,'report_sha256':digest(out/'report.json'),'games':len(raw),'score':record['score'],'ci95_wilson':record['ci95_wilson'],'compute_verified':compute,'final_server_announced_rating':record['final_rating']});return record

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',default='runs/ladder/time_manager_100');a=p.parse_args();r=run(a.output);print(json.dumps({k:v for k,v in r.items() if k not in ('settings','results','ratings')}),flush=True)
 if not r['complete']:raise SystemExit(1)
if __name__=='__main__':main()
