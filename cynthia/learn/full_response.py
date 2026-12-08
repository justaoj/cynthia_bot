"""Public-opponent prediction assists complete native root payoff tables."""
import collections,time
from types import SimpleNamespace
from poke_engine import monte_carlo_tree_search
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import to_id
from cynthia.engine.floor import project_option
from cynthia.engine.full_payoff import sampled_child,continuation,response_scores,terminal
from cynthia.learn.native_assistance import PredictedResponseFloor,opponent_prediction_view,probabilities
from cynthia.search.view import public_knowledge

class FullResponseFloor(PredictedResponseFloor):
 def choose(self,tracker,request):
  started=time.perf_counter();budget=self.time.available(getattr(tracker,'remaining_seconds',None));actions=legal_actions(request)
  if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):actions=[a for a in actions if a.command.startswith('move ')] or actions
  if not actions:raise ValueError('No legal action')
  effective_worlds=1 if budget<250 else self.worlds
  d=dict(engine='complete_native_payoff_response',weight=self.weight,worlds_configured=self.worlds,worlds_requested=effective_worlds,worlds_completed=0,world_errors=[],native_ms_requested=0,native_visits=0,network_ms=0.,network_calls=0,complete_cells=0,expected_cells=0,configured_aggregate_budget_ms=self.time.budget_ms,tables=[],chance_samples_per_cell=1)
  self.last_diagnostics=d
  if len(actions)==1:d['no_search']='single legal action';return actions[0]
  if any(p.get('reviving') for p in request.get('side',{}).get('pokemon',[])):
   d['fallback_reason']='revival request projected directly';return self.fallback.choose(tracker,request)
  prepaid=self.damage_preprocess_ms;self.damage_preprocess_ms=0.
  for name in ('damage_memory','speed_memory','item_memory'):getattr(self,name).start(tracker,request)
  tracker.turn_moves=list(self.turn_moves);known=public_knowledge(self.public or tracker,tracker.own);worlds=[]
  try:
   for _ in range(effective_worlds):
    world=self.build_world(tracker,request,self.rng.getrandbits(63));worlds.append({'world':world,'state':self.convert_world(world)})
   # Same probe share in every world; both players' visits come from this search.
   probe=min(max(1,int(budget*.10/effective_worlds)),max(0,int((budget-prepaid-(time.perf_counter()-started)*1000-5)/effective_worlds)))
   if probe<1:raise ValueError('No time for complete root probes')
   total=collections.Counter();common=None
   for w in worlds:
    r=monte_carlo_tree_search(w['state'],duration_ms=probe,threads=1);d['native_ms_requested']+=probe;d['native_visits']+=r.total_visits
    mapped={a.command:x.move_choice for x in r.side_one if (a:=project_option(x.move_choice,w['world'],actions)) is not None}
    mass=sum(x.visits for x in r.side_one if project_option(x.move_choice,w['world'],actions) is not None) or 1
    for x in r.side_one:
     a=project_option(x.move_choice,w['world'],actions)
     if a:total[a.command]+=x.visits/mass
    common=set(mapped) if common is None else common&set(mapped);w['options']=mapped
    w['columns']=[x.move_choice for x in sorted(r.side_two,key=lambda x:(-x.visits,x.move_choice))[:4]]
   rows=sorted(common or (),key=lambda a:(-total[a],a))[:4]
   if not rows:raise ValueError('No common native root move')
   cells=[]
   for w in worlds:
    if not w['columns']:raise ValueError('No native opponent replies')
    # Compute the same public/sampled-private prior for all lambda values, so
    # offline sharing does not give lambda0 a different search allocation.
    before=time.perf_counter();opponent,q=opponent_prediction_view(w['state'],known,tracker);prior,_=probabilities(self.neural,opponent,q)
    aa=legal_actions(q);mapping=SimpleNamespace(own_switches={to_id(p['details'].split(',')[0]):i+1 for i,p in enumerate(q['side']['pokemon']) if not p['active']})
    w['prior']={b:prior.get(a.command,0.) if (a:=project_option(b,mapping,aa)) else 0. for b in w['columns']}
    d['network_ms']+=(time.perf_counter()-before)*1000;d['network_calls']+=1;w['matrix']=[]
    for a in rows:
     for b in w['columns']:cells.append((w,sampled_child(w['state'],w['options'][a],b,self.rng)))
   d['expected_cells']=len(cells);nonterminal=sum(terminal(child) is None for _,child in cells)
   # The native timer checks in batches; reserve3ms per cell for that
   # granularity and Python/native crossings, not additional search time.
   reserve=max(5,3*nonterminal)
   available=min(budget-prepaid-(time.perf_counter()-started)*1000-reserve,budget-d['native_ms_requested']-d['network_ms']-reserve)
   duration=int(available/max(1,nonterminal))
   if nonterminal and duration<1:raise ValueError('Insufficient complete-table continuation budget')
   d['cell_native_ms']=duration;d['continuation_reserve_ms']=reserve;d['root_rows']=rows
   for w,child in cells:
    value,allocated,visits=continuation(child,duration);w['matrix'].append(value);d['native_ms_requested']+=allocated;d['native_visits']+=visits;d['complete_cells']+=1
   # Tables are consumed only after every selected cell has been populated.
   scores=collections.Counter()
   for w in worlds:
    d['tables'].append({'rows':rows,'columns':w['columns'],'matrix':w['matrix'],'prior':w['prior']})
    for a,v in response_scores(w['matrix'],rows,w['columns'],w['prior'],self.weight).items():scores[a]+=v/len(worlds)
   d['worlds_completed']=len(worlds);d['scores']=dict(scores);d['wall_seconds']=time.perf_counter()-started
   best=max(scores,key=scores.get);return next(a for a in actions if a.command==best)
  except (ValueError,KeyError,TypeError,IndexError) as error:
   d['world_errors'].append(type(error).__name__+': '+str(error));d['fallback_reason']='No complete full payoff estimate';d['wall_seconds']=time.perf_counter()-started
   return self.fallback.choose(tracker,request)
