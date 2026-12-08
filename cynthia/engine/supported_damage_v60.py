"""Abstain when the unchanged native model rejects every original role.

No interval/slack/factor changes. Unexplained observations remain diagnostics;
they cannot repeatedly flatten informative odds through the numerical floor.
This separate prototype accepts only public observations and our private HP.
"""
from .conditional_damage_v20 import ConditionalDamageMemory
from .damage_search_v28 import DamageSearchFloor

class SupportedDamageMemory(ConditionalDamageMemory):
 def __init__(self):
  super().__init__();self.abstention_count=0;self.abstentions=[]
 def reset(self):
  super().reset();self.abstention_count=0;self.abstentions=[]
 def _finish(self):
  pending=self.pending;species=pending.get('species') if pending else None;before=len(self.history.get(species,[]));super()._finish();rows=self.history.get(species,[])
  if len(rows)!=before+1:return
  observation=rows[-1]
  if observation['factors'] and set(observation['factors'].values())=={.02}:
   rows.pop()
   if not rows:self.history.pop(species,None)
   self.abstention_count+=1
   if len(self.abstentions)<50:self.abstentions.append({'species':species,**observation,'reason':'Unchanged native damage model rejects every original role;no relative evidence admitted'})

class SupportedDamageFloor(DamageSearchFloor):
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs);self.damage_memory=SupportedDamageMemory()
