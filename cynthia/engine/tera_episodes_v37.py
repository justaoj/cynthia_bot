"""Unselected unique Tera-owner linkage inside sampled Illusion hypotheses.

An empirical refutation remains a hypothesis. Within that hypothesis, a team's
single Tera owner links later explicit tera:Type returns even without new moves.
Corrected borrowed-item core parsers are used in every inference branch.
"""
import copy,random
from dataclasses import asdict
from cynthia.beliefs.model import Evidence
from cynthia.battle.borrowed_items_v32 import BorrowedItemMixin,BorrowedItemTracker,BorrowedPressureTracker
from cynthia.battle.tracker import to_id
from .appearance_episodes_v31 import AppearanceEpisodeTracker,episode_model as base_model,supporters,fingerprint
from .live_pressure_v17 import LivePressureMovesFloor
from .identity_history_v7 import inference_view
from .worlds import canonical


class TeraEpisodeTracker(BorrowedItemMixin,AppearanceEpisodeTracker):
 def __init__(self,side):
  super().__init__(side);self.inference=BorrowedItemTracker(side);self.no_illusion=BorrowedPressureTracker(side)
 def line(self,line):
  super().line(line);parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:]
  if event=='start':self.inference=BorrowedItemTracker(self.own);self.no_illusion=BorrowedPressureTracker(self.own)
  # Effects of someone else's food are not evidence about original held items.
  if event=='move' and len(args)>1 and to_id(args[1]) in {'bugbite','pluck','fling'}:
   current=self.public_mechanics.get('appearance_episodes',{}).get('current')
   if current:current['unsupported']=True


def episode_model(tracker):
 model=base_model(tracker)
 if model is None:return None
 teras={ep['tera_type'] for ep in model['episodes'] if ep['tera_type']}
 if len(teras)!=1:return model
 tera=next(iter(teras));memo=tracker.public_mechanics['appearance_episodes'];entries=memo['closed']+([memo['current']] if memo['current'] else []);already={ep['serial'] for ep in model['episodes']}
 linked=[ep for ep in entries if not ep['unsupported'] and ep['tera_type']==tera and ep['serial'] not in already]
 if not linked:return model
 episodes=sorted(model['episodes']+linked,key=lambda ep:ep['serial'])
 items={ep['item'] for ep in episodes if ep['item'] is not None};abilities={ep['ability'] for ep in episodes if ep['ability'] is not None}
 if len(items)>1 or len(abilities)>1 or any(ep['current_item']=='' for ep in episodes):return None
 evidence=Evidence(moves={m for ep in episodes for m in ep['moves'] if m!='struggle'},item=next(iter(items),None),ability=next(iter(abilities),None),tera_type=tera);forms={s:supporters(s,evidence) for s in model['forms']};forms={s:roles for s,roles in forms.items() if roles}
 if not forms:return None
 return {'episodes':episodes,'forms':forms,'evidence':evidence,'latest':episodes[-1]}


def episode_inference_view(tracker,seed):
 base=inference_view(tracker);model=episode_model(tracker)
 if model is None:return base,None
 foe='p2' if tracker.own=='p1' else 'p1';original=base.sides[foe]
 if any(canonical(m.species) in {'zoroark','zoroarkhisui'} for m in original.pokemon.values()):return base,None
 rng=random.Random(seed^0xC31A);forms=list(model['forms']);form=rng.choices(forms,weights=[sum(c['count'] for c,w in model['forms'][s]) for s in forms],k=1)[0];view=copy.copy(base);view.sides=dict(base.sides);side=copy.deepcopy(original);view.sides[foe]=side
 rejected={ep['history_fingerprint'] for ep in model['episodes'] if ep['history_fingerprint']};side.identity_history=[h for h in side.identity_history if fingerprint(h) not in rejected]
 latest=model['latest'];current=tracker.public_mechanics['appearance_episodes'].get('current');active=bool(current and current['serial']==latest['serial']);source=original.pokemon.get(latest['name']);body=asdict(source) if active and source is not None else latest['body']
 if not body or source is None:return base,None
 inferred=copy.deepcopy(source)
 for key,value in body.items():setattr(inferred,key,copy.deepcopy(value))
 inferred.name='hypothesis:'+form;inferred.species=form;inferred.original_species='';inferred.transformed=False;inferred.temporary_ability=False;inferred.ability=inferred.base_ability='illusion';inferred.item=latest['current_item'] if latest['current_item'] is not None else model['evidence'].item;inferred.last_item='';inferred.tera=latest['tera_type'] or '';inferred.tera_type=latest['tera_type'] or '';inferred.original_moves={};inferred.moves={m:{'pp':None,'used':sum(ep['moves'].get(m,0) for ep in model['episodes'])} for m in model['evidence'].moves}
 if not active:inferred.boosts={};inferred.volatiles={}
 side.pokemon[inferred.name]=inferred
 if active:
  previous=base.appearance_before.get(foe)
  if not previous or previous[0]!=latest['name']:return base,None
  side.pokemon[latest['name']]=copy.deepcopy(previous[1]);side.active=inferred.name;view.appearance_confirmed={**base.appearance_confirmed,foe:True}
 return view,{'form':form,'refuted_entries':[ep['serial'] for ep in model['episodes']],'active_identity_hypothesis':active,'basis':'Finite original-role hypothesis with unique public Tera-owner linkage;not public identity confirmation','unknown_PP_retained':True}


class TeraEpisodeFloor(LivePressureMovesFloor):
 def build_world(self,tracker,request,seed):
  view,model=episode_inference_view(tracker,seed)
  if model is None:return super().build_world(tracker,request,seed)
  old_view=getattr(self,'_identity_view_cache',None);old_active=getattr(self,'_identity_cache_active',False);self._identity_view_cache=view;self._identity_cache_active=True
  try:world=super().build_world(tracker,request,seed)
  finally:self._identity_view_cache=old_view;self._identity_cache_active=old_active
  world.appearance_episode_hypothesis=model
  return world
