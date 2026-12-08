"""Public-only ability effect lifecycle, isolated from frozen historical policies."""
from cynthia.battle.tracker import to_id
from cynthia.battle.no_target_v45 import NoTargetMovesTracker
from cynthia.engine.supported_damage_v60 import SupportedDamageFloor

def suppressed(tracker,sid):
 mon=tracker.sides[sid].pokemon.get(tracker.sides[sid].active)
 if mon and any(k in mon.volatiles for k in ('gastroacid','abilitysuppressed')):return True
 return any((m:=side.pokemon.get(side.active)) and m.ability=='neutralizinggas' for side in tracker.sides.values())

class AbilityEffectTrackerMixin:
 def line(self,line):
  before={sid:side.active for sid,side in self.sides.items()}
  super().line(line)
  if not line.startswith('|'):return
  parts=line.split('|')[1:];event,args=parts[0],parts[1:]
  effects=self.public_mechanics.setdefault('ability_effects_v108',{})
  if event=='start':effects.clear();return
  if event=='upkeep':
   for sid,side in self.sides.items():
    memo=effects.get(sid+':'+str(side.active),{})
    if memo.get('slowstart_remaining',0) and not suppressed(self,sid) and (self.turn>memo.get('entry_turn',self.turn) or memo.get('acquired_while_active')):
     memo['slowstart_remaining']-=1
   return
  if not args or args[0][:2] not in self.sides:return
  sid=args[0][:2];name=self.aliases.get((sid,args[0].split(': ',1)[-1]),args[0].split(': ',1)[-1]);key=sid+':'+name
  if event in {'switch','drag'}:
   effects.pop(sid+':'+str(before[sid]),None);effects[key]={'entry_turn':self.turn};return
  if event=='replace' and before[sid]!=name:effects[key]=effects.pop(sid+':'+str(before[sid]),{});return
  if event=='faint':effects.pop(key,None);return
  if event in {'-endability','-transform'}:
   prior=effects.get(key,{})
   effects[key]={'entry_turn':prior.get('entry_turn',self.turn)}
   return
  memo=effects.setdefault(key,{})
  if event in {'-start','-end'} and len(args)>1:
   effect=to_id(args[1]).removeprefix('ability')
   if effect in {'slowstart','flashfire'}:
    field='slowstart_remaining' if effect=='slowstart' else 'flashfire_active'
    if event=='-end':memo.pop(field,None)
    elif effect=='slowstart':
     memo.update(slowstart_remaining=5,source_ability='slowstart',acquired_while_active=self.turn>memo.get('entry_turn',self.turn))
    else:memo.update(flashfire_active=True,source_ability='flashfire')
  if event=='-ability' and len(args)>1 and memo.get('source_ability') and to_id(args[1])!=memo['source_ability']:
   memo.pop('slowstart_remaining',None);memo.pop('flashfire_active',None)

class AbilityMovesTracker(AbilityEffectTrackerMixin,NoTargetMovesTracker):pass

def correct_ability_effects(world,tracker):
 foe='p2' if tracker.own=='p1' else 'p1'
 effects=getattr(tracker,'public_mechanics',{}).get('ability_effects_v108',{})
 for sid,side in zip((tracker.own,foe),world.frame['sides']):
  mon=side['pokemon'][side['active_index']];memo=effects.get(sid+':'+str(mon.get('name')),{})
  volatile=mon.setdefault('volatiles',{})
  # Prefix spellings are tracker protocol tags, not native volatile enum names.
  volatile.pop('abilityslowstart',None);volatile.pop('abilityflashfire',None)
  if suppressed(tracker,sid):continue
  if mon.get('ability')=='slowstart' and memo.get('slowstart_remaining',0)>0:
   volatile['slowstart']={'duration':memo['slowstart_remaining'],'public_lifecycle':True}
  if mon.get('ability')=='flashfire' and memo.get('flashfire_active'):
   volatile['flashfire']={'public_lifecycle':True}
 return world

class AbilityDamageFloor(SupportedDamageFloor):
 def build_world(self,tracker,request,seed):
  return correct_ability_effects(super().build_world(tracker,request,seed),tracker)
