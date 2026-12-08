"""Public residual ticks for duration projection, including forced replacements.

Turn numbers do not advance before every request. End-of-turn replacements can
arrive after residual timers decrement but before the next |turn| message.
Only public timer elapsed counts change; parent duration/item assumptions stay.
"""
from cynthia.battle.tracker import to_id
from .live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
TIMED_SIDES={'reflect','lightscreen','auroraveil','tailwind','safeguard','mist','luckychant'}


class ResidualClockTracker(LivePressureMovesTracker):
 def line(self,line):
  super().line(line)
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
  if event=='start':self.public_mechanics['residual_clocks']={'weather':None,'fields':{},'sides':{'p1':{},'p2':{}}}
  clock=self.public_mechanics.get('residual_clocks')
  if clock is None:return
  if event=='-weather' and args:
   if args[0]=='none':clock['weather']=None
   elif '[upkeep]' not in args:clock['weather']={'id':to_id(args[0]),'elapsed':0}
  elif event in {'-fieldstart','-fieldend'} and args:
   key=to_id(args[0].removeprefix('move: '))
   if event=='-fieldstart':clock['fields'][key]={'elapsed':0}
   else:clock['fields'].pop(key,None)
  elif event in {'-sidestart','-sideend'} and len(args)>1 and args[0][:2] in clock['sides']:
   key=to_id(args[1].removeprefix('move: '));side=clock['sides'][args[0][:2]]
   if key in TIMED_SIDES:
    if event=='-sidestart':side.setdefault(key,{'elapsed':0})
    else:side.pop(key,None)
  elif event=='-swapsideconditions':clock['sides']['p1'],clock['sides']['p2']=clock['sides']['p2'],clock['sides']['p1']
  elif event=='upkeep':
   if clock['weather']:clock['weather']['elapsed']+=1
   for memo in clock['fields'].values():memo['elapsed']+=1
   for side in clock['sides'].values():
    for memo in side.values():memo['elapsed']+=1


def correct_residual_clocks(world,tracker):
 clock=getattr(tracker,'public_mechanics',{}).get('residual_clocks')
 if clock is None:raise ValueError('Public residual clock memory required')
 frame=world.frame
 if frame.get('weather') and clock['weather'] and to_id(frame['weather'])==clock['weather']['id']:frame['weather_turns']=max(1,5-clock['weather']['elapsed'])
 for field in ('terrain','trickroom'):
  key=frame.get('terrain') if field=='terrain' else 'trickroom'
  if frame.get(field) and key in clock['fields']:frame[field+'_turns']=max(1,5-clock['fields'][key]['elapsed'])
 foe='p2' if tracker.own=='p1' else 'p1'
 for sid,side in zip((tracker.own,foe),frame['sides']):
  clay=any(p.get('item')=='lightclay' for p in side['pokemon'])
  for key,entry in side.get('conditions',{}).items():
   memo=clock['sides'][sid].get(key)
   if memo:
    base=(8 if clay else 5) if key in {'reflect','lightscreen','auroraveil'} else 4 if key=='tailwind' else 5
    entry['duration']=max(1,base-memo['elapsed'])
 return world


class ResidualClockFloor(LivePressureMovesFloor):
 def build_world(self,tracker,request,seed):return correct_residual_clocks(super().build_world(tracker,request,seed),tracker)
