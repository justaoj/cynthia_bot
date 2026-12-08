"""Unselected own-PP-only projection; no residual-clock or Tera changes.

Only private-request-seeded PP may be retained across synthetic requests.
A separate live-target parser updates those values without changing core state.
Unmodeled PP modifiers invalidate the cache until another exact private request.
"""
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker,BorrowedPressureTracker
from cynthia.battle.tracker import to_id
from .damage_search_v28 import DamageSearchFloor


class CachedOwnPPTracker(BorrowedMovesTracker):
 def __init__(self,side):
  super().__init__(side);self.pp_reference=BorrowedPressureTracker(side)

 def line(self,line):
  super().line(line)
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
  if event=='start':
   self.pp_reference=BorrowedPressureTracker(self.own);self.public_mechanics['private_pp_cache']={}
  self.pp_reference.line(line);cache=self.public_mechanics.setdefault('private_pp_cache',{})
  if event=='-transform' and args and args[0][:2]==self.own:cache.pop(args[0].split(': ',1)[-1],None)
  if event=='move' and len(args)>1:
   move=to_id(args[1])
   if move in {'lunardance','healingwish','mimic','sketch'}:cache.clear()
   if move in {'spite','eeriespell'}:
    target=args[2] if len(args)>2 else ''
    if target.startswith(self.own):cache.pop(target.split(': ',1)[-1],None)
   if args[0][:2]==self.own:self._retain_known_reference(cache)
  if event=='-activate' and len(args)>1 and args[0][:2]==self.own:
   if args[1] in {'move: Spite','move: Eerie Spell'}:cache.pop(args[0].split(': ',1)[-1],None)
   elif args[1]=='item: Leppa Berry':self._retain_known_reference(cache)

 def _retain_known_reference(self,cache):
  side=self.pp_reference.sides[self.own];mon=side.pokemon.get(side.active)
  if not mon or mon.transformed:return
  for move in list(cache.get(mon.name,{})):
   value=mon.moves.get(move,{}).get('pp')
   if value is not None:cache[mon.name][move]=value

 def update_request(self,request):
  super().update_request(request);self.pp_reference.update_request(request);cache=self.public_mechanics.setdefault('private_pp_cache',{});active=(request or {}).get('active') or []
  if not active:return
  side=self.pp_reference.sides[self.own];mon=side.pokemon.get(side.active)
  if not mon or mon.transformed:
   if mon:cache.pop(mon.name,None)
   return
  for move in active[0].get('moves',[]):
   if move.get('pp') is not None:cache.setdefault(mon.name,{})[move['id']]=move['pp']


def correct_cached_own_pp(world,tracker):
 cache=tracker.public_mechanics.get('private_pp_cache',{})
 for mon in world.frame['sides'][0]['pokemon']:
  source=tracker.sides[tracker.own].pokemon.get(mon.get('name'))
  if source is None or source.transformed:continue
  for entry in mon['moves']:
   value=cache.get(mon['name'],{}).get(entry['id'])
   if value is not None and source.moves.get(entry['id'],{}).get('pp') is None:entry['pp']=value
 return world


class CachedOwnPPFloor(DamageSearchFloor):
 def build_world(self,tracker,request,seed):return correct_cached_own_pp(super().build_world(tracker,request,seed),tracker)
