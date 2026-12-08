"""Unselected duration projection only when cast-time length is knowable.

Public upkeep counts elapsed turns. Duration is fixed at casting; later item
loss cannot shorten an existing effect. Unknown opponent extension items keep
the frozen parent's projection unchanged. No hidden label enters this module.
"""
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.battle.tracker import to_id
from .damage_search_v28 import DamageSearchFloor
SCREENS={'reflect','lightscreen','auroraveil'}
SIDES=SCREENS|{'tailwind','safeguard','mist','luckychant'}
ROCKS={'raindance':'damprock','sunnyday':'heatrock','sandstorm':'smoothrock','snow':'icyrock','hail':'icyrock'}


class KnownClockTracker(BorrowedMovesTracker):
 def _source(self,ident):
  return {'side':ident[:2],'name':ident.split(': ',1)[-1]} if ident.startswith(('p1','p2')) and ': ' in ident else None
 def _held(self,source):
  if source is None:return None
  sid=source['side'];name=self.aliases.get((sid,source['name']),source['name']);mon=self.sides[sid].pokemon.get(name)
  if mon is None or (sid!=self.own and 'item' not in self.appearance_reveals.get(sid,set())):return None
  return mon.item
 def _duration(self,entry):
  if entry['base'] is not None:return
  item=self._held(entry['source'])
  if item is not None:entry['base']=8 if item==entry['extension'] else 5
 def _entry(self,source,extension=None,base=None):
  entry={'elapsed':0,'base':base,'source':source,'extension':extension,'item_changed':False}
  if base is None:self._duration(entry)
  return entry
 def _all(self,memo):
  return ([memo['weather']] if memo['weather'] else [])+list(memo['fields'].values())+[entry for side in memo['sides'].values() for entry in side.values()]
 def line(self,line):
  super().line(line);parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
  if event=='start':self.public_mechanics['known_clocks']={'weather':None,'fields':{},'sides':{'p1':{},'p2':{}},'last_move':None};return
  memo=self.public_mechanics.get('known_clocks')
  if memo is None:return
  if event=='move' and len(args)>1:memo['last_move']={'source':self._source(args[0]),'move':to_id(args[1])}
  if event in {'-item','-enditem'} and args:
   changed=self._source(args[0])
   for entry in self._all(memo):
    source=entry['source']
    if source and changed and source['side']==changed['side'] and self.aliases.get((source['side'],source['name']),source['name'])==self.aliases.get((changed['side'],changed['name']),changed['name']):entry['item_changed']=True
  last=memo['last_move'];source=next((self._source(a[5:]) for a in args if a.startswith('[of] ')),None)
  if event=='-weather' and args:
   key=to_id(args[0])
   if key=='none':memo['weather']=None
   elif '[upkeep]' not in args:
    if source is None and last and last['move']==key:source=last['source']
    memo['weather']={'id':key,**self._entry(source,ROCKS[key])} if key in ROCKS else None
  elif event in {'-fieldstart','-fieldend'} and args:
   key=to_id(args[0].removeprefix('move: '))
   if event=='-fieldend':memo['fields'].pop(key,None)
   elif key=='trickroom':memo['fields'][key]=self._entry(None,base=5)
   elif key in {'electricterrain','grassyterrain','mistyterrain','psychicterrain'}:
    if source is None and last and last['move']==key:source=last['source']
    memo['fields'][key]=self._entry(source,'terrainextender')
  elif event in {'-sidestart','-sideend'} and len(args)>1 and args[0][:2] in memo['sides']:
   key=to_id(args[1].removeprefix('move: '));sid=args[0][:2];side=memo['sides'][sid]
   if key in SIDES:
    if event=='-sideend':side.pop(key,None)
    elif key not in side:
     caster=last['source'] if last and last['move']==key and last['source'] and last['source']['side']==sid else None
     side[key]=self._entry(caster,'lightclay') if key in SCREENS else self._entry(None,base=4 if key=='tailwind' else 5)
  elif event=='-swapsideconditions':memo['sides']['p1'],memo['sides']['p2']=memo['sides']['p2'],memo['sides']['p1']
  elif event=='upkeep':
   for entry in self._all(memo):entry['elapsed']+=1
 def update_request(self,request):
  super().update_request(request);memo=self.public_mechanics.get('known_clocks')
  if memo is None:return
  # Initial entry abilities precede the first private request. Learn that own
  # cast's item only if public protocol reports no intervening item mutation.
  for entry in self._all(memo):
   if entry['source'] and entry['source']['side']==self.own and not entry['item_changed']:self._duration(entry)


def correct_known_clocks(world,tracker):
 memo=tracker.public_mechanics.get('known_clocks',{});frame=world.frame;weather=memo.get('weather')
 def remaining(entry):return max(1,entry['base']-entry['elapsed'])
 if weather and weather['base'] is not None and to_id(frame.get('weather',''))==weather['id']:frame['weather_turns']=remaining(weather)
 for field,key in [('terrain',to_id(frame.get('terrain',''))),('trickroom','trickroom')]:
  entry=memo.get('fields',{}).get(key)
  if frame.get(field) and entry and entry['base'] is not None:frame[field+'_turns']=remaining(entry)
 foe='p2' if tracker.own=='p1' else 'p1'
 for sid,side in zip((tracker.own,foe),frame['sides']):
  for key,condition in side.get('conditions',{}).items():
   entry=memo.get('sides',{}).get(sid,{}).get(key)
   if entry and entry['base'] is not None:condition['duration']=remaining(entry)
 return world


class KnownClockFloor(DamageSearchFloor):
 def build_world(self,tracker,request,seed):return correct_known_clocks(super().build_world(tracker,request,seed),tracker)
