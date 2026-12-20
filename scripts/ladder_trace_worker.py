"""Read-only instrumentation around the frozen corrected native floor."""
import collections,copy,json,time
from pathlib import Path
CAPTURE=[];NATIVE=None;PROJECT=None;TRACE=None;POSITIONS=None

def append(path,row):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('a') as stream:stream.write(json.dumps(row,default=list,separators=(',',':'))+'\n')

def mcts(*args,**kwargs):
 entry={'duration_ms':kwargs.get('duration_ms',1000),'mapping':{},'one':[],'two':[]};CAPTURE.append(entry)
 result=NATIVE(*args,**kwargs)
 for key,side in (('one',result.side_one),('two',result.side_two)):
  entry[key]=[{'option':x.move_choice,'visits':x.visits,'score':x.total_score} for x in side]
 return result

def projection(option,world,actions):
 action=PROJECT(option,world,actions)
 if CAPTURE and action is not None:CAPTURE[-1]['mapping'][option]=action.command
 return action

def summarize(diag,calls,chosen):
 totals=collections.defaultdict(lambda:[0.,0]);phases=[];at=0
 for expected in diag.get('ladder_phase_native_ms',[sum(c['duration_ms'] for c in calls)]):
  group=[];allocated=0
  while at<len(calls) and allocated<expected:
   c=calls[at];group.append(c);allocated+=c['duration_ms'];at+=1
  if group:phases.append((expected,group))
 for c in calls:
  for x in c['one']:
   action=c['mapping'].get(x['option'])
   if action:totals[action][0]+=x['score'];totals[action][1]+=x['visits']
 opp=collections.Counter();weights=sum(w for w,g in phases if any(sum(x['visits'] for x in c['two']) for c in g))
 for weight,group in phases:
  valid=[c for c in group if sum(x['visits'] for x in c['two'])]
  for c in valid:
   mass=sum(x['visits'] for x in c['two'])
   for x in c['two']:opp[x['option']]+=weight/max(1,weights)/len(valid)*x['visits']/mass
 shares=diag.get('shares',{});top=[]
 for a,share in sorted(shares.items(),key=lambda x:(-x[1],x[0]))[:5]:
  score,visits=totals[a];top.append({'action':a,'visit_share':share,'native_visits':visits,'mean_value':score/visits if visits else None})
 return {'worker_chosen_action':chosen,'top_actions':top,'predicted_opponent_action_distribution':dict(opp),'opponent_distribution_kind':'native MCTS root visit policy averaged over sampled public-belief worlds and allocated search phases','explicit_learned_opponent_model':False,'mean_value_kind':'sum native root total_score / sum native root visits across sampled worlds and phases','no_search_reason':diag.get('no_search') or diag.get('fallback_reason')}

def initialize(seed,config,target,trace_path):
 global NATIVE,PROJECT,TRACE,POSITIONS
 from cynthia.client.ladder_initializer import initialize as stock
 stock(seed,config,target,None)
 from cynthia.client import worker
 from cynthia.engine import floor
 NATIVE=floor.monte_carlo_tree_search;PROJECT=floor.project_option;floor.monte_carlo_tree_search=mcts;floor.project_option=projection
 TRACE=Path(trace_path);POSITIONS=TRACE.parent/'telemetry'/(TRACE.stem.replace('.decisions','')+'.positions.jsonl')
 worker._POLICY.trace_instrumentation='scripts.ladder_trace_worker'

def choose_result(snapshot,request):
 from cynthia.client import worker
 from cynthia.eval.position_corpus import save_memories
 pinned=worker._POLICY;policy=pinned.policy;tracker=worker.restore(snapshot);episode=getattr(tracker,'policy_episode',None)
 if episode!=pinned.episode:pinned.episode=episode;policy.turn_moves=[];policy.reset_episode()
 delta=getattr(tracker,'policy_public_delta','')
 if delta:policy.observe_public(delta,tracker.own)
 # Only structured current public facts, private-own request and observed-evidence
 # memories are persisted. No raw protocol/chat/HTML or future opponent truth.
 saved=copy.deepcopy(snapshot);saved.pop('policy_public_delta',None)
 position={'id':f'live:{episode}:{request.get("rqid")}','battle_id':episode,'turn':snapshot.get('turn'),'rqid':request.get('rqid'),'snapshot':saved,'request':copy.deepcopy(request),'memories':save_memories(policy),'turn_moves':list(policy.turn_moves),'rng_state':policy.rng.getstate(),'at':time.time(),'exact_information_snapshot':True,'captured_monotonic':time.monotonic(),'timer_state':copy.deepcopy(policy.bank.__dict__),'prepaid_observation_ms':policy.damage_preprocess_ms,'native_rng_seed_available':False}
 CAPTURE.clear();started=time.perf_counter();action=policy.choose(tracker,request);diag={**policy.last_diagnostics,'native_identity':pinned.identity};details=summarize(diag,CAPTURE,action.command);diag.update(details);pinned.last_diagnostics=diag
 keys=['timer_bank_bound_seconds','timer_bank_source','ladder_cap_ms','ladder_probe_ms','ladder_gap','ladder_extended','ladder_forced','ladder_total_ms','ladder_safety_ms','ladder_deadline_remaining_ms','ladder_phase_native_ms','native_ms_requested','native_visits','fallback_reason']
 append(TRACE,{'room':episode,'rqid':request.get('rqid'),'at':time.time(),**{k:diag[k] for k in keys if k in diag},**details})
 position['worker_chosen_action']=action.command;append(POSITIONS,position)
 return {'command':action.command,'diagnostics':{**diag,'worker_seconds':time.perf_counter()-started}}
