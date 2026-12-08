"""Retain exact own PP across synthetic locked-move requests without PP fields.

Ordinary private requests remain authoritative. Synthetic continuation requests
omit PP and must not erase the last exact value. This changes only projected
own PP; the core tracker and opponent hypothesis state remain untouched.
"""
from cynthia.battle.tracker import to_id
from .residual_clock_v23 import ResidualClockTracker,ResidualClockFloor


class PrivatePPTracker(ResidualClockTracker):
 def line(self,line):
  super().line(line)
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
  if event=='start':self.public_mechanics['private_pp_cache']={}
  cache=self.public_mechanics.get('private_pp_cache')
  if cache is None:return
  if event=='-transform' and args and args[0][:2]==self.own:cache.pop(args[0].split(': ',1)[-1],None)
  if event=='move' and len(args)>1:
   move=to_id(args[1])
   if move in {'lunardance','healingwish','mimic','sketch'}:cache.clear()
   if args[0][:2]!=self.own:return
   mon=self.sides[self.own].pokemon.get(self.sides[self.own].active)
   if not mon or mon.transformed:return
   # An exact value retained by the parent after this public use already
   # includes ordinary PP/Pressure charging. Continuations have unknown PP
   # in the parent and keep the preceding exact cache instead.
   for ident,entry in mon.moves.items():
    if entry.get('pp') is not None:cache.setdefault(mon.name,{})[ident]=entry['pp']

 def update_request(self,request):
  super().update_request(request)
  cache=self.public_mechanics.setdefault('private_pp_cache',{})
  active=(request or {}).get('active') or []
  if not active:return
  for data in (request or {}).get('side',{}).get('pokemon',[]):
   if not data.get('active'):continue
   name=data['ident'].split(': ',1)[-1];mon=self.sides[self.own].pokemon.get(name)
   if not mon or mon.transformed:cache.pop(name,None);continue
   for move in active[0].get('moves',[]):
    if move.get('pp') is not None:cache.setdefault(name,{})[move['id']]=move['pp']


def correct_private_pp(world,tracker):
 cache=getattr(tracker,'public_mechanics',{}).get('private_pp_cache')
 if cache is None:raise ValueError('Private PP cache required')
 for mon in world.frame['sides'][0]['pokemon']:
  source=tracker.sides[tracker.own].pokemon.get(mon.get('name'))
  if not source or source.transformed:continue
  for entry in mon['moves']:
   known=cache.get(mon['name'],{}).get(entry['id']);public=source.moves.get(entry['id'],{})
   if known is not None and public.get('pp') is None:entry['pp']=known
 return world


class PrivatePPFloor(ResidualClockFloor):
 def build_world(self,tracker,request,seed):return correct_private_pp(super().build_world(tracker,request,seed),tracker)
