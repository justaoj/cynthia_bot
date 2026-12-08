"""Learned components evaluated over the promoted corrected floor inputs.

Only the action likelihood or Python search changes between each candidate and
its Snow/ability floor control. No hidden simulator truth enters these agents.
"""
import time
from cynthia.engine.ability_effects_v108 import correct_ability_effects
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor,normalize_weather_frame
from cynthia.engine.mechanics import build_world
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.conditional_items_v14 import finish_conditional_world
from cynthia.engine.conditional_moves_v16 import project_move_pp
from cynthia.engine.time_manager import TimeManager
from cynthia.learn.action_beliefs import ActionWeightedFloor
from cynthia.search.uct_batched import BatchedLearningSearch

class ActionLikelihoodFloor(ActionWeightedFloor,SnowAbilityDamageFloor):
 def __init__(self,checkpoint,budget_ms=500,worlds=4,seed=0,adaptive=False,choice='argmax'):
  if adaptive or choice!='argmax':raise ValueError('Learned comparison uses fixed argmax')
  super().__init__(checkpoint,budget_ms,worlds,seed)
  self.action_totals={'weighted_decisions':0,'nonuniform_decisions':0}

 def reset_episode(self):
  super().reset_episode()
  self.public=None;self.pending=None;self.history=[];self.prepared=[];self.likelihood_cache={};self.event_counter=0
  self.action_totals={'weighted_decisions':0,'nonuniform_decisions':0}

 def observe_public(self,text,own_side=None):
  before=self.damage_preprocess_ms;start=time.perf_counter();super().observe_public(text,own_side)
  self.damage_preprocess_ms+=max(0.,(time.perf_counter()-start)*1000-(self.damage_preprocess_ms-before))

 def propose_world(self,tracker,request,seed,opponent_team=None):
  if opponent_team is None:return SnowAbilityDamageFloor.build_world(self,tracker,request,seed)
  view=inference_view(tracker);world=build_world(view,request,seed,opponent_team)
  world=finish_conditional_world(world,tracker,view);project_move_pp(world,tracker)
  world=correct_ability_effects(world,tracker);world.frame=normalize_weather_frame(world.frame)
  return world

 def convert_world(self,world):return SnowAbilityDamageFloor.convert_world(self,world)

 def choose(self,tracker,request):
  action=super().choose(tracker,request);d=self.last_diagnostics
  weights=d.get('importance_weights',[])
  if weights:
   self.action_totals['weighted_decisions']+=1
   self.action_totals['nonuniform_decisions']+=int(max(weights)-min(weights)>1e-9)
  d.update(self.action_totals)
  return action

class LearningFloor(BatchedLearningSearch):
 def __init__(self,checkpoint,budget_ms=500,worlds=4,seed=0,adaptive=False,choice='argmax'):
  if adaptive or choice!='argmax':raise ValueError('Learned comparison uses fixed argmax')
  super().__init__(checkpoint,budget_ms,worlds,seed)
  self.corrected=SnowAbilityDamageFloor(budget_ms=budget_ms,worlds=worlds,seed=seed,adaptive=False,choice='argmax')

 def reset_episode(self):
  self.corrected.reset_episode();self.public=None;self.turn_moves=[]

 def observe_public(self,text,own_side=None):
  before=self.corrected.damage_preprocess_ms;started=time.perf_counter()
  self.corrected.observe_public(text,own_side)
  super().observe_public(text,own_side)
  self.corrected.damage_preprocess_ms+=max(0.,(time.perf_counter()-started)*1000-(self.corrected.damage_preprocess_ms-before))

 def build_world(self,tracker,request,seed):return self.corrected.build_world(tracker,request,seed)
 def convert_world(self,world):return self.corrected.convert_world(world)

 def choose(self,tracker,request):
  original=self.time;start=time.perf_counter();self.corrected.damage_memory.start(tracker,request)
  spent=self.corrected.damage_preprocess_ms+(time.perf_counter()-start)*1000;self.corrected.damage_preprocess_ms=0.
  self.time=TimeManager(max(1,original.budget_ms-int(spent+.999)),original.adaptive)
  try:return super().choose(tracker,request)
  finally:
   self.time=original
   self.last_diagnostics.update(configured_aggregate_budget_ms=original.budget_ms,damage_preprocess_ms=spent)
