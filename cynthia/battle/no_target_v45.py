"""No-target move annotations are not roster observations or Pressure targets.

A failed move can mention an internal nickname without a combatant slot. Keep
its actor/move/use annotation,but never create a Pokémon from that target text.
All ordinary targeted moves retain the frozen borrowed-item parser semantics.
"""
from .borrowed_items_v32 import BorrowedItemTracker,BorrowedPressureTracker,BorrowedMovesTracker


class NoTargetMixin:
 def pressure_active(self,mon,side):
  return False if getattr(self,'_parsing_no_target_move',False) else super().pressure_active(mon,side)
 def line(self,line):
  parts=line.split('|');no_target=len(parts)>5 and parts[1]=='move' and '[notarget]' in parts[5:];previous=getattr(self,'_parsing_no_target_move',False)
  if no_target:
   parts[4]='';line='|'.join(parts);self._parsing_no_target_move=True
  try:super().line(line)
  finally:self._parsing_no_target_move=previous
  if no_target:self.public_mechanics['no_target_moves_seen']=self.public_mechanics.get('no_target_moves_seen',0)+1


class NoTargetItemTracker(NoTargetMixin,BorrowedItemTracker):pass
class NoTargetPressureTracker(NoTargetMixin,BorrowedPressureTracker):pass


class NoTargetMovesTracker(NoTargetMixin,BorrowedMovesTracker):
 def __init__(self,side):
  super().__init__(side);self.inference=NoTargetItemTracker(side);self.no_illusion=NoTargetPressureTracker(side)
 def line(self,line):
  super().line(line)
  if line.split('|')[1:2]==['start']:self.inference=NoTargetItemTracker(self.own);self.no_illusion=NoTargetPressureTracker(self.own)
