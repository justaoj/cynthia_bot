"""Third damage-evidence attempt: conditional current items and exact HP bins.

The native85..100% interval/two-HP slack and0.02 soft factor are unchanged.
No complete sampled opposing team with Illusion may use these observations.
This is uncalibrated and unselected; no truth label is accepted at runtime.
"""
import copy,math
from poke_engine import calculate_damage
from cynthia.battle.tracker import to_id
from .damage_evidence_v11 import TeraSafeDamageMemory
from .damage_evidence_v10 import candidate_key,damage_likelihood as old_likelihood,UNSUPPORTED_ABILITIES
from .identity_history_v7 import inference_view
from .conditional_items_v14 import family
from .conditional_moves_v16 import move_facts
from .context_v4 import convert_context
from .worlds import canonical,priors,stats_for

RESIST_BERRIES={k+'berry' for k in ('occa','passho','wacan','rindo','yache','chople','kebia','shuca','coba','payapa','tanga','charti','kasib','haban','colbur','babiri','roseli','chilan')}
OUT_OF_SCOPE_ABILITIES=UNSUPPORTED_ABILITIES|{'rivalry','terashell','terashift','teraformzero'}

def conditional_damage_view(tracker):
 memo=getattr(tracker,'public_mechanics',{})
 if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)) or getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)):return None
 facts=tracker.conditional_items() if hasattr(tracker,'conditional_items') else memo.get('conditional_current_items',{})
 view=copy.copy(inference_view(tracker));foe='p2' if tracker.own=='p1' else 'p1';side=view.sides[foe];name=side.active;mon=side.pokemon.get(name);fact=facts.get(name)
 if not mon or not fact or fact['unsupported_body'] or family(fact['species'])!=family(mon.species):return None
 view.sides=dict(view.sides);branch=copy.copy(side);branch.pokemon=dict(side.pokemon);mon=copy.copy(mon);mon.item=fact['item'];branch.pokemon[name]=mon;view.sides[foe]=branch;view.appearance_confirmed={**view.appearance_confirmed,foe:True}
 return view

def prediction_bounds(candidate,pending,move):
 values=stats_for(candidate);maximum=values['hp'];display,scale=pending['foe_hp_display'];low=max(1,((display-1)*maximum)//scale+1);high=min(maximum,(display*maximum)//scale);results=[]
 for hp in sorted({low,high}):
  frame=copy.deepcopy(pending['frame']);side=frame['sides'][1];mon=side['pokemon'][side['active_index']];mon.update(stats={k:v for k,v in values.items() if k!='hp'},maxhp=maximum,hp=hp,ability=pending['foe_ability'] or candidate['ability'],base_ability=candidate['ability'],item=candidate['item'] if pending['foe_item'] is None else pending['foe_item'],level=candidate['level'],nature=candidate.get('nature','Serious'),evs=candidate.get('evs',{}))
  _,damage=calculate_damage(convert_context(frame),'splash',move,False)
  if not damage or damage[0]<1:return None
  results.append(damage[0])
 return min(results),max(results)

def damage_likelihood(candidate,observations):
 # Retain positive support even after many correlated soft observations.
 return max(1e-12,old_likelihood(candidate,observations))

def conditional_damage_likelihood(candidate,observations,team,tracker):
 return damage_likelihood(candidate,observations) if move_facts(tracker,team) else 1.

class ConditionalDamageMemory(TeraSafeDamageMemory):
 def reset(self):self.pending=None;self.history={}

 def start(self,tracker,request):
  self.pending=None;view=conditional_damage_view(tracker)
  if view is None:return
  foe='p2' if view.own=='p1' else 'p1';mon=view.sides[foe].pokemon.get(view.sides[foe].active);own=view.sides[view.own].pokemon.get(view.sides[view.own].active)
  if not mon or not own or canonical(mon.species) in {'greninja','greninjabond'} or own.item in RESIST_BERRIES or own.ability in OUT_OF_SCOPE_ABILITIES:return
  candidates=priors().data['species'].get(canonical(mon.species),{}).get('sets',[])
  if not candidates or any(c['ability'] in OUT_OF_SCOPE_ABILITIES for c in candidates):return
  super().start(view,request)
  if self.pending is not None:
   if any(to_id(p.get('ability',''))=='illusion' for p in self.pending['frame']['sides'][1]['pokemon']):self.pending=None;return
   self.pending['foe_hp_display']=(mon.hp,mon.maxhp)

 def _finish(self):
  p=self.pending;self.pending=None
  if not p or p['invalid'] or p['damage'] is None:return
  factors={};predictions={}
  for c in priors().data['species'][p['species']]['sets']:
   try:bounds=prediction_bounds(c,p,p['move'])
   except (ValueError,TypeError,IndexError):return
   if bounds is None:return
   key=candidate_key(c);consistent=math.floor(.85*bounds[0])-2<=p['damage']<=bounds[1]+2;factors[key]=1. if consistent else .02;predictions[key]=bounds
  if not factors:return
  self.history.setdefault(p['species'],[]).append({'name':p['name'],'turn':p['turn'],'move':p['move'],'damage':p['damage'],'factors':factors,'predicted_normal_maxima_ranges':predictions,'foe_item':p['foe_item'],'foe_hp_display':p['foe_hp_display'],'scope':'Conditional no-Illusion stable first single noncritical hit; exact own HP; public current item; endpoint-marginalized HP bin;85..100% plus2HP slack;soft only'})

 def feed(self,text):
  for line in text.splitlines():
   parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else ''
   if event=='start':self.reset()
   if event in {'cant','faint'} and self.pending and self.pending['move'] is None:self.pending=None
   super().feed(line)
