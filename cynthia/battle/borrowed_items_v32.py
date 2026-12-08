"""Versioned correction: item effects do not always reveal a held item.

Bug Bite/Pluck stolen food and Fling's target effects do not equip the consumer.
Only matching public effect annotations in that move's short window are ignored
for held-item inference. The ordinary health/status/ability parsing still runs.
"""
import copy
from .tracker import Tracker,to_id
from cynthia.engine.live_pressure_v17 import LivePressureTracker,LivePressureMovesTracker


class BorrowedItemMixin:
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs)
  if not hasattr(self,'public_mechanics'):self.public_mechanics={}
  self.public_mechanics.setdefault('borrowed_item_effects',{'effects':{},'fling':None})

 def _effect_identity(self,ident):
  sid=ident[:2];name=ident.split(': ',1)[-1];return sid+':'+self.aliases.get((sid,name),name)

 def line(self,line):
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:];memo=self.public_mechanics.setdefault('borrowed_item_effects',{'effects':{},'fling':None})
  if event in {'start','turn','upkeep','switch','drag','replace','move'}:
   memo['effects']={};memo['fling']=None
  if event=='move' and len(args)>2 and to_id(args[1])=='fling':memo['fling']={'actor':self._effect_identity(args[0]),'target':self._effect_identity(args[2])}
  if event=='-enditem' and len(args)>1:
   item=to_id(args[1]);consumer=next((a[5:] for a in args[2:] if a.startswith('[of] ')),None)
   if '[from] stealeat' in args and consumer:memo['effects'][self._effect_identity(consumer)]=item
   fling=memo['fling']
   if fling and fling['actor']==self._effect_identity(args[0]) and any(to_id(a.removeprefix('[from] '))=='fling' for a in args[2:] if a.startswith('[from] ')):memo['effects'][fling['target']]=item
  restore=[]
  if args and event not in {'-ability','-item','-enditem','-transform'}:
   for value in args:
    if not value.startswith('[from] item: '):continue
    bearer=args[0] if event=='-heal' else next((a[5:] for a in args if a.startswith('[of] ')),args[0]);ident=self._effect_identity(bearer);item=to_id(value[len('[from] item: '):])
    fling=memo['fling'];donor=next((a[5:] for a in args if a.startswith('[of] ')),None)
    if fling and ident==fling['target'] and donor and self._effect_identity(donor)==fling['actor']:memo['effects'][ident]=item
    if memo['effects'].get(ident)!=item:continue
    sid,name=ident.split(':',1);mon=self.sides.get(sid).pokemon.get(name) if sid in self.sides else None
    if mon is not None:restore.append((mon,mon.item,sid,'item' in self.appearance_reveals.get(sid,set())))
  super().line(line)
  for mon,item,sid,previously_revealed in restore:
   mon.item=item
   if not previously_revealed:self.appearance_reveals.setdefault(sid,set()).discard('item')
  if event=='start':self.public_mechanics['borrowed_item_effects']={'effects':{},'fling':None}

 def snapshot(self):
  result=super().snapshot()
  if 'public_mechanics' not in result:result['public_mechanics']=copy.deepcopy(self.public_mechanics)
  return result


class BorrowedItemTracker(BorrowedItemMixin,Tracker):pass
class BorrowedPressureTracker(BorrowedItemMixin,LivePressureTracker):pass


class BorrowedMovesTracker(BorrowedItemMixin,LivePressureMovesTracker):
 def __init__(self,side):
  super().__init__(side);self.inference=BorrowedItemTracker(side);self.no_illusion=BorrowedPressureTracker(side)
 def line(self,line):
  super().line(line)
  if line.split('|')[1:2]==['start']:
   self.inference=BorrowedItemTracker(self.own);self.no_illusion=BorrowedPressureTracker(self.own)
