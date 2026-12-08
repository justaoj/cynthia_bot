"""Bench HP at exit, conditioned on a sampled no-Illusion team.

No identity is publicly confirmed by this memory. Only a sampled Regenerator
bench receives the absolute switch-out HP interval; other fields stay frozen.
"""
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.battle.tracker import to_id
from .bench_recovery_v9 import BLOCKERS
from .conditional_items_v14 import family
from .damage_search_v28 import DamageSearchFloor


class ConditionalRecoveryTracker(BorrowedMovesTracker):
 def __init__(self,side):
  super().__init__(side);self.public_mechanics.setdefault('conditional_bench_recovery',{});self.public_mechanics.setdefault('recovery_gas_seen',False)

 def line(self,line):
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:];foe='p2' if self.own=='p1' else 'p1';outgoing=None
  if event in {'switch','drag'} and args and args[0][:2]==foe:
   side=self.no_illusion.sides[foe];mon=side.pokemon.get(side.active)
   gas=any(m.ability=='neutralizinggas' for branch in (self,self.no_illusion) for s in branch.sides.values() for m in [s.pokemon.get(s.active)] if m)
   if mon and mon.hp is not None and mon.hp>0 and mon.maxhp and not mon.transformed and not mon.temporary_ability and not BLOCKERS.intersection(mon.volatiles) and not gas and not self.public_mechanics.get('recovery_gas_seen'):
    outgoing={'name':mon.name,'species':mon.species,'hp':mon.hp,'maxhp':mon.maxhp,'ability_at_exit':mon.ability,'turn':self.turn}
  super().line(line)
  memo=self.public_mechanics
  if event=='start':memo['conditional_bench_recovery']={};memo['recovery_gas_seen']=False
  if any(m.ability=='neutralizinggas' for branch in (self,self.no_illusion) for s in branch.sides.values() for m in [s.pokemon.get(s.active)] if m):memo['recovery_gas_seen']=True;memo['conditional_bench_recovery']={}
  facts=memo.setdefault('conditional_bench_recovery',{})
  if outgoing and not memo.get('recovery_gas_seen'):facts[outgoing['name']]=outgoing
  if event in {'switch','drag','replace','faint'} and args and args[0][:2]==foe:
   name=self.no_illusion.sides[foe].active if event!='faint' else args[0].split(': ',1)[-1];facts.pop(name,None)


def correct_conditional_recovery(world,tracker):
 memo=getattr(tracker,'public_mechanics',{});team=world.sampled_sets
 if len(team or [])!=6 or any(to_id(c.get('ability',''))=='illusion' for c in team):return world
 if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)) or getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)) or memo.get('recovery_gas_seen'):return world
 side=world.frame['sides'][1]
 for index,mon in enumerate(side['pokemon']):
  if index==side['active_index'] or mon.get('ability')!='regenerator' or mon['hp']<=0:continue
  fact=memo.get('conditional_bench_recovery',{}).get(mon.get('name'))
  if not fact or fact['ability_at_exit'] not in {None,'regenerator'} or family(fact['species'])!=family(mon['id']):continue
  maximum=mon['maxhp'];low=max(0,fact['hp']-1)*maximum//fact['maxhp']+1;high=fact['hp']*maximum//fact['maxhp'];low=min(maximum,low+maximum//3);high=min(maximum,high+maximum//3)
  mon['hp']=(low+high)//2;mon['hp_interval']=[low,high]
 return world


class ConditionalRecoveryFloor(DamageSearchFloor):
 def build_world(self,tracker,request,seed):return correct_conditional_recovery(super().build_world(tracker,request,seed),tracker)
