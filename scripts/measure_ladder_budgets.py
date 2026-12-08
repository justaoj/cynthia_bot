"""Fixed corrected-floor2/4/8s agreement, using existing frozen expert labels."""
import fcntl,gzip,json,subprocess,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest,core_limit
from cynthia.eval.position_corpus import load_position
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.engine.time_manager import TimeManager
from cynthia.eval.statistics import wilson
POLICY=None
BUDGETS=(2000,4000,8000)
def initialize():
 global POLICY
 import poke_engine
 assert digest(next(Path(poke_engine.__file__).parent.glob('*.so')))==NATIVE_SHA
 POLICY=SnowAbilityDamageFloor(budget_ms=8000,worlds=4,seed=0)
def choose(row):
 results={}
 for budget in BUDGETS:
  t,q=load_position(POLICY,row);POLICY.rng.seed(row['search_seed']);POLICY.time=TimeManager(budget,False);start=time.perf_counter();a=POLICY.choose(t,q);d=POLICY.last_diagnostics
  results[str(budget)]={'command':a.command,'native_ms_requested':d.get('native_ms_requested',0),'native_visits':d.get('native_visits',0),'seconds':time.perf_counter()-start,'world_errors':d.get('world_errors',[]),'fallback':bool(d.get('fallback_reason'))}
 return {'index':row['index'],'id':row['id'],'results':results}
def main():
 out=ROOT/'runs/positions/ladder_budgets';out.mkdir(parents=True,exist_ok=True)
 lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (out/'report.json').exists():print((out/'report.json').read_text());return
 corpus=ROOT/'runs/positions/native_assistance';labels={r['index']:r for r in map(json.loads,(corpus/'labels.jsonl').read_text().splitlines())}
 with gzip.open(corpus/'positions.jsonl.gz','rt') as f:positions=[json.loads(x) for x in f]
 cores,cap=core_limit();config={'budgets':list(BUDGETS),'worlds':4,'workers':cap,'performance_cores':cores,'threads':1,'positions_sha256':digest(corpus/'positions.jsonl.gz'),'labels_sha256':digest(corpus/'labels.jsonl'),'sources':{s:digest(ROOT/s) for s in ['scripts/measure_ladder_budgets.py','cynthia/eval/position_corpus.py','cynthia/engine/floor.py','cynthia/engine/snow_state_v130.py']},'native_sha256':NATIVE_SHA,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 settings=out/'settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert old==config
 else:atomic(settings,config)
 journal=out/'choices.jsonl';rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];done={r['index'] for r in rows};started=time.time()
 with ProcessPoolExecutor(max_workers=cap,initializer=initialize) as pool,journal.open('a') as log:
  for future in as_completed([pool.submit(choose,r) for r in positions if r['index'] not in done]):
   r=future.result();rows.append(r);log.write(json.dumps(r)+'\n');log.flush();atomic(out/'progress.json',{'positions':len(rows),'target':2000,'elapsed_seconds_this_session':time.time()-started,'workers':cap,'finished':False})
 assert len(rows)==2000 and len({r['index'] for r in rows})==2000
 result={}
 for budget in BUDGETS:
  n=sum(r['results'][str(budget)]['command']==labels[r['index']]['label'] for r in rows)
  result[str(budget)]={'agreement_count':n,'positions':2000,'agreement':n/2000,'ci95_wilson':wilson(n,2000-n)}
 report={'finished':True,'settings':config,'results':result,'journal_sha256':digest(journal),'teacher_ms':10000,'seconds_this_session':time.time()-started}
 atomic(out/'report.json',report)
 # One independent journal/label/CI/allowance review, with no extra searches.
 raw=[json.loads(x) for x in journal.read_text().splitlines()]
 for budget in BUDGETS:
  count=0
  for r in raw:
   z=r['results'][str(budget)];assert z['native_ms_requested']<=budget;count+=z['command']==labels[r['index']]['label']
  assert count==result[str(budget)]['agreement_count'] and wilson(count,2000-count)==result[str(budget)]['ci95_wilson']
 atomic(out/'verification.json',{'verified':True,'report_sha256':digest(out/'report.json'),'positions':2000,'results':result,'native_allowances_verified':True,'workers':cap,'threads':1});atomic(out/'progress.json',{'positions':2000,'target':2000,'finished':True});print(json.dumps(result),flush=True)
if __name__=='__main__':main()
