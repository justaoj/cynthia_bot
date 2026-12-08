"""Resumable paired internal400s against the promoted corrected floor.

Players choose concurrently through symmetric one-process transports. The
simulator exposes only each player's public log and their private request.
"""
import argparse,collections,fcntl,hashlib,json,subprocess,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.statistics import paired_interval,wilson
ROOT=Path(__file__).resolve().parents[1]
CONFIG={};CREATED=[];FIXTURES=[]
from cynthia.eval.simulator import Simulator
class RecordingSimulator(Simulator):
 def call(self,**query):
  state=super().call(**query)
  if query.get('op')=='init':FIXTURES.append({'team_hashes':[hashlib.sha256(json.dumps(v['request']['side']['pokemon'],sort_keys=True).encode()).hexdigest() for v in state['views']],'battle_seed':query['seed'],'team_seeds':[query['p1']['seed'],query['p2']['seed']]})
  return state
def initialize(config):
 global CONFIG
 CONFIG=config

def factory(kind,seed):
 from cynthia.engine.remote_component import RemoteComponent
 p=RemoteComponent(kind,CONFIG['checkpoint'],CONFIG['budget_ms'],CONFIG['worlds'],seed);CREATED.append((kind,p));return p

def game(task):
 from scripts import evaluate as base
 from cynthia.eval.simultaneous_v67 import game as play
 from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
 base.make_policy=factory;base.Tracker=AbilityMovesTracker;base.Simulator=RecordingSimulator;CREATED.clear();FIXTURES.clear()
 try:
  try:r=play(task)
  except Exception as error:r={'seed':task[0],'swap':task[1],'winner':None,'turns':0,'crashes':1,'timeouts':int(isinstance(error,TimeoutError)),'score':None,'error_type':type(error).__name__,'error':str(error),'decision_seconds':[],'policy_timings':{},'search_diagnostics':{}}
  r.update(fixture={**FIXTURES[0],'candidate_side':'p2' if task[1] else 'p1'} if FIXTURES else None,code_version=CONFIG['code_version'],policy_native_identities={kind:p.native_identity for kind,p in CREATED},component_metrics={kind:p.component_metrics for kind,p in CREATED});return r
 finally:
  for kind,p in CREATED:p.close()
  CREATED.clear()

def hashes(checkpoint):
 sources={}
 for file in ['runs/tracker/snow_input_gate_v133.json','runs/tracker/ability_effects_gate_v106.json','runs/tracker/supported_input_gate_v63.json']:
  d=json.loads((ROOT/file).read_text());sources.update(d['source_hashes']);sources[file]=hashlib.sha256((ROOT/file).read_bytes()).hexdigest()
 for s in ['cynthia/engine/floor.py','cynthia/engine/time_manager.py','data/dex_features_v2.json','data/tracker_feature_compatibility.json','scripts/evaluate_components.py','scripts/component_worker.py','cynthia/engine/remote_component.py','cynthia/engine/remote_native.py','cynthia/eval/simultaneous_v67.py','scripts/evaluate.py','cynthia/eval/simulator.py','scripts/simulator.cjs','cynthia/eval/statistics.py','cynthia/learn/floor_components.py','cynthia/learn/action_beliefs.py','cynthia/search/uct.py','cynthia/search/uct_batched.py','cynthia/search/view.py','cynthia/learn/inference.py','cynthia/learn/features.py','cynthia/learn/features_v2.py','cynthia/learn/model.py','cynthia/learn/model_v2.py',checkpoint]:sources[s]=hashlib.sha256((ROOT/s).read_bytes()).hexdigest()
 return sources

def main():
 p=argparse.ArgumentParser();p.add_argument('--candidate',choices=['actionlikelihood','learningsearch'],required=True);p.add_argument('--games',type=int,default=400);p.add_argument('--pair-offset',type=int,required=True);p.add_argument('--budget-ms',type=int,default=500);p.add_argument('--worlds',type=int,default=4);p.add_argument('--workers',type=int,default=4);p.add_argument('--checkpoint',default='runs/models/replays_full_pool_v2/model_100.pt');p.add_argument('--output',required=True);a=p.parse_args();assert a.games%2==0
 out=ROOT/a.output;out.parent.mkdir(exist_ok=True,parents=True);lock=out.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);configfile=out.with_suffix('.settings.json');journal=out.with_suffix('.games.jsonl');source_hashes=hashes(a.checkpoint);config={**vars(a),'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'source_hashes':source_hashes,'native_threads_each':1,'decision_workers_each':1,'wall_guard_ms':max(1000,2*a.budget_ms),'tracker':'cynthia.engine.ability_effects_v108.AbilityMovesTracker','floor':'cynthia.engine.snow_state_v130.SnowAbilityDamageFloor'}
 if configfile.exists():
  prior=json.loads(configfile.read_text());config['code_version']=prior['code_version'];assert prior==config,'Settings/source changed; preserve frozen journal'
 else:atomic(configfile,config)
 rows=[json.loads(s) for s in journal.read_text().splitlines()] if journal.exists() else [];done={(r['seed'],r['swap']) for r in rows};assert len(done)==len(rows)
 expected={(i,s) for i in range(a.pair_offset,a.pair_offset+a.games//2) for s in (False,True)};assert done<=expected
 tasks=[(i,s,a.candidate,'floor') for i,s in sorted(expected-done)];started=time.time()
 with ProcessPoolExecutor(max_workers=a.workers,initializer=initialize,initargs=(config,)) as pool,journal.open('a') as stream:
  pending=[pool.submit(game,t) for t in tasks]
  for future in as_completed(pending):
   r=future.result();stream.write(json.dumps(r,default=list)+'\n');stream.flush();rows.append(r);progress={'completed_attempts':len(rows),'target':a.games,'crashes':sum(r['crashes'] for r in rows),'timeouts':sum(r['timeouts'] for r in rows),'candidate':a.candidate,'finished':False,'partial_strength_scores_not_inspected':True};atomic(out.with_suffix('.progress.json'),progress)
   if a.games==400:
    status=ROOT/'STATUS.md'
    if status.exists():
     import re
     status.write_text(re.sub(r'\*\*\d+/400 games completed\*\*',f'**{len(rows)}/400 games completed**',status.read_text(),count=1))
 valid=[r for r in rows if r['score'] is not None];wins=sum(r['score']==1 for r in valid);losses=sum(r['score']==0 for r in valid);ties=sum(r['score']==.5 for r in valid);pair_scores=[]
 for seed in range(a.pair_offset,a.pair_offset+a.games//2):
  pair=[r for r in valid if r['seed']==seed]
  if len(pair)==2:pair_scores.append(sum(r['score'] for r in pair)/2)
 operations={'crashes':sum(r['crashes'] for r in rows),'timeouts':sum(r['timeouts'] for r in rows),'budget_overruns':sum(m.get('budget_overruns',0) for r in rows for m in r.get('component_metrics',{}).values())};unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in source_hashes.items());complete=len(rows)==len(valid)==a.games and len(pair_scores)==a.games//2;ci=paired_interval(pair_scores);timings={};diagnostics={}
 for kind in [a.candidate,'floor']:
  entries=[r.get('policy_timings',{}).get(kind,{}) for r in rows];count=sum(e.get('count',0) for e in entries);timings[kind]={'count':count,'mean_seconds':sum(e.get('sum',0) for e in entries)/count if count else None,'max_seconds':max((e.get('max',0) for e in entries),default=0)}
  ds=[r.get('search_diagnostics',{}).get(kind,{}) for r in rows];diagnostics[kind]={'world_errors':sum(r.get('component_metrics',{}).get(kind,{}).get('world_errors',0) for r in rows),'fallbacks':sum(r.get('component_metrics',{}).get(kind,{}).get('fallbacks',0) for r in rows),'native_visits':sum(e.get('native_visits',0) for e in ds),'weighted_decisions':sum(r.get('component_metrics',{}).get(kind,{}).get('weighted_decisions',0) for r in rows),'nonuniform_decisions':sum(r.get('component_metrics',{}).get(kind,{}).get('nonuniform_decisions',0) for r in rows),'python_iterations':sum(r.get('component_metrics',{}).get(kind,{}).get('python_iterations',0) for r in rows),'network_batches':sum(r.get('component_metrics',{}).get(kind,{}).get('network_batches',0) for r in rows)}
 activity=diagnostics[a.candidate]['nonuniform_decisions']>0 if a.candidate=='actionlikelihood' else diagnostics[a.candidate]['python_iterations']>0 and diagnostics[a.candidate]['network_batches']>0
 passed=complete and activity and a.games>=400 and not any(operations.values()) and unchanged and ci[0]>.5
 result={'candidate':a.candidate,'opponent':'promoted Snow/ability floor','games':len(valid),'attempted_games':len(rows),'wins':wins,'losses':losses,'ties':ties,'score':(wins+.5*ties)/len(valid) if valid else None,'ci95_paired':ci,'ci95_wilson':wilson(wins,losses,ties),'paired_seeds':True,'sides_swapped':True,'complete':complete,'equal_compute':True,'settings':config,'source_unchanged':unchanged,'operations':operations,'policy_timings':timings,'diagnostics':diagnostics,'component_activity_verified':activity,'internal_gate_pass':passed,'eligible_for_foulplay':passed,'average_turns':sum(r['turns'] for r in valid)/len(valid) if valid else None,'seconds_this_attempt':time.time()-started,'results':rows};atomic(out,result);atomic(out.with_suffix('.progress.json'),{'completed_attempts':len(rows),'target':a.games,'finished':True,'internal_gate_pass':passed});print(json.dumps({k:v for k,v in result.items() if k not in ['results','settings']},indent=2))
if __name__=='__main__':main()
