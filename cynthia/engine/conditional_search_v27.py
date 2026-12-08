"""Unselected mechanics candidate: audited soft damage plus public-state fixes."""
import copy,random,time
from .private_pp_v24 import PrivatePPFloor,correct_private_pp
from .residual_clock_v23 import correct_residual_clocks
from .conditional_damage_v20 import ConditionalDamageMemory,damage_likelihood
from .conditional_moves_v16 import move_facts,move_entries,project_move_pp
from .conditional_origins_v15 import origin_facts
from .conditional_items_v14 import family,finish_conditional_world
from .identity_history_v7 import inference_view
from .mechanics import prepare_tracker,build_world
from .worlds import canonical,effective_mon
from .time_manager import TimeManager
from cynthia.beliefs.evidence import original_set_evidence


class ConditionalSearchFloor(PrivatePPFloor):
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs);self.damage_memory=ConditionalDamageMemory();self.damage_preprocess_ms=0.

 def reset_episode(self):
  super().reset_episode();self.damage_memory.reset();self.damage_preprocess_ms=0.

 def observe_public(self,text,own_side=None):
  start=time.perf_counter();super().observe_public(text,own_side);self.damage_memory.feed(text);self.damage_preprocess_ms+=(time.perf_counter()-start)*1000

 def choose(self,tracker,request):
  start=time.perf_counter();self.damage_memory.start(tracker,request);spent=self.damage_preprocess_ms+(time.perf_counter()-start)*1000;self.damage_preprocess_ms=0.;original=self.time
  # Include the extra evidence work inside the same configured aggregate cap.
  self.time=TimeManager(max(1,original.budget_ms-int(spent+.999)),original.adaptive)
  try:action=super().choose(tracker,request)
  finally:self.time=original
  self.last_diagnostics.update(damage_observations=sum(map(len,self.damage_memory.history.values())),damage_preprocess_ms=spent,configured_aggregate_budget_ms=original.budget_ms)
  return action

 def build_world(self,tracker,request,seed):
  world=super().build_world(tracker,request,seed);facts=move_facts(tracker,world.sampled_sets)
  if not facts or not self.damage_memory.history:return world
  view=getattr(self,'_identity_view_cache',None) or inference_view(tracker);prepared,_=prepare_tracker(view,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe];team=copy.deepcopy(world.sampled_sets);origins=origin_facts(tracker,team);rng=random.Random(seed^0xC27A);changed=False
  for index,candidate in enumerate(team):
   species=canonical(candidate['species']);observations=self.damage_memory.history.get(species,[])
   if not observations:continue
   match=next(((name,f) for name,f in facts.items() if not f['unsupported_body'] and family(f['species'])==family(species) and name in side.pokemon),None)
   if not match:continue
   name,fact=match;mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
   if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
   _,entries=move_entries(species,original_set_evidence(conditional,foe,name),fact,self.speed_memory.history.get(species,[]),self.item_memory.history.get(species,[]),origins.get(name))
   if not entries:raise ValueError('Parent role posterior has no support for '+species)
   factors=[damage_likelihood(c,observations) for c,w in entries]
   if max(factors)==min(factors):continue
   team[index]=rng.choices([c for c,w in entries],weights=[w*f for (c,w),f in zip(entries,factors)],k=1)[0];changed=True
  if not changed:return world
  world=finish_conditional_world(build_world(view,request,seed,team),tracker,view);project_move_pp(world,tracker);correct_residual_clocks(world,tracker);correct_private_pp(world,tracker);world.conditional_damage_resampled=True
  return world
