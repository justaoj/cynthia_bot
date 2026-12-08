"""Experimental per-entry evidence for sampled Illusion team hypotheses.

Historical displayed-body abilities/items never become facts about a new entry.
Finite empirical support selects a model hypothesis, never public identity proof.
Core Tracker and all existing policies remain untouched.
"""
import copy,hashlib,json,random
from dataclasses import asdict
from functools import lru_cache
from cynthia.battle.tracker import to_id
from cynthia.beliefs.model import Evidence
from .live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
from .identity_history_v7 import inference_view,BORROWED
from .worlds import canonical,priors
from .tera_return_v11 import detail_tera


def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True,default=list).encode()).hexdigest()


class AppearanceEpisodeTracker(LivePressureMovesTracker):
 def line(self,line):
  parts=line.split('|')[1:] if line.startswith('|') else [];event=parts[0] if parts else '';args=parts[1:];foe='p2' if self.own=='p1' else 'p1';memo=self.public_mechanics.get('appearance_episodes');side=self.inference.sides[foe];old=side.pokemon.get(side.active);closing=event in {'switch','drag'} and args and args[0][:2]==foe;body=asdict(old) if old and closing else None;before=len(side.identity_history)
  super().line(line)
  if event=='start':self.public_mechanics['appearance_episodes']={'serial':0,'current':None,'closed':[],'receipt_seen':False};return
  memo=self.public_mechanics.get('appearance_episodes')
  if memo is None:return
  side=self.inference.sides[foe]
  if event in {'switch','drag'} and args and args[0][:2]==foe:
   previous=memo['current']
   if previous:
    closed=copy.deepcopy(previous);closed['body']=body;closed['history_fingerprint']=fingerprint(side.identity_history[-1]) if len(side.identity_history)>before else None;memo['closed'].append(closed)
   mon=side.pokemon[side.active];memo['serial']+=1;memo['current']={'serial':memo['serial'],'name':mon.name,'species':canonical(mon.species),'moves':{},'item':None,'current_item':None,'ability':None,'tera_type':detail_tera(args[1]) or None,'unsupported':False,'body':None,'history_fingerprint':None}
  ep=memo['current']
  if event=='-item':memo['receipt_seen']=True
  if not ep:return
  def current(ident):return ident[:2]==foe and ident.split(': ',1)[-1]==ep['name']
  if event=='move' and len(args)>1:
   move=to_id(args[1])
   if move in BORROWED:ep['unsupported']=True
   if current(args[0]) and '[from]' not in line:ep['moves'][move]=ep['moves'].get(move,0)+1
  if event=='-ability' and len(args)>1 and current(args[0]) and not any(a.startswith('[from]') for a in args[2:]):ep['ability']=to_id(args[1])
  if event=='-terastallize' and len(args)>1 and current(args[0]):ep['tera_type']=args[1]
  if event in {'-item','-enditem'} and len(args)>1 and current(args[0]):
   ep['current_item']='' if event=='-enditem' else to_id(args[1])
   if not memo['receipt_seen'] and not self.public_mechanics.get('transfers_seen'):ep['item']=to_id(args[1])
  for value in args:
   if not value.startswith('[from] item: '):continue
   bearer=args[0] if event=='-heal' else next((a[5:] for a in args if a.startswith('[of] ')),args[0] if args else '')
   if current(bearer):
    item=to_id(value[len('[from] item: '):]);ep['current_item']=item
    if not memo['receipt_seen'] and not self.public_mechanics.get('transfers_seen'):ep['item']=item


@lru_cache(maxsize=100000)
def role_support(species,moves,item,ability,tera_type):
 return tuple(priors().posterior(species,Evidence(moves=set(moves),item=item,ability=ability,tera_type=tera_type)))


def supporters(species,evidence):
 return role_support(species,tuple(sorted(evidence.moves)),evidence.item,evidence.ability,evidence.tera_type)


def episode_model(tracker):
 memo=getattr(tracker,'public_mechanics',{});episodes=memo.get('appearance_episodes',{})
 if getattr(tracker,'conditional_items_disabled',memo.get('conditional_items_disabled',False)) or getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)):return None
 if episodes.get('receipt_seen') or memo.get('transfers_seen'):return None
 entries=episodes.get('closed',[])+([episodes['current']] if episodes.get('current') else []);refuted=[];b=priors()
 for ep in entries:
  if ep['unsupported'] or ep['species'] not in b.data['species'] or not ep['moves']:continue
  evidence=Evidence(moves=set(ep['moves'])-{'struggle'},item=ep['item'],ability=ep['ability'],tera_type=ep['tera_type'])
  if supporters(ep['species'],evidence):continue
  possible=[s for s in ('zoroark','zoroarkhisui') if supporters(s,evidence)]
  if not possible:continue  # Unsupported finite-pool evidence stays explicit in parent.
  if ep['current_item']=='':return None  # No ghost original item after removal.
  refuted.append(ep)
 if not refuted:return None
 items={e['item'] for e in refuted if e['item'] is not None};abilities={e['ability'] for e in refuted if e['ability'] is not None};teras={e['tera_type'] for e in refuted if e['tera_type'] is not None}
 if len(items)>1 or len(abilities)>1 or len(teras)>1:return None
 evidence=Evidence(moves={m for e in refuted for m in e['moves'] if m!='struggle'},item=next(iter(items),None),ability=next(iter(abilities),None),tera_type=next(iter(teras),None));forms={s:supporters(s,evidence) for s in ('zoroark','zoroarkhisui')};forms={s:v for s,v in forms.items() if v}
 if not forms:return None
 return {'episodes':refuted,'forms':forms,'evidence':evidence,'latest':max(refuted,key=lambda e:e['serial'])}


def episode_inference_view(tracker,seed):
 base=inference_view(tracker);model=episode_model(tracker)
 if model is None:return base,None
 foe='p2' if tracker.own=='p1' else 'p1';original=base.sides[foe]
 if any(canonical(m.species) in {'zoroark','zoroarkhisui'} for m in original.pokemon.values()):return base,None
 rng=random.Random(seed^0xC31A);forms=list(model['forms']);form=rng.choices(forms,weights=[sum(c['count'] for c,w in model['forms'][s]) for s in forms],k=1)[0];view=copy.copy(base);view.sides=dict(base.sides);side=copy.deepcopy(original);view.sides[foe]=side
 rejected={e['history_fingerprint'] for e in model['episodes'] if e['history_fingerprint']};side.identity_history=[h for h in side.identity_history if fingerprint(h) not in rejected]
 latest=model['latest'];current=getattr(tracker,'public_mechanics',{}).get('appearance_episodes',{}).get('current');active=bool(current and current['serial']==latest['serial']);source=original.pokemon.get(latest['name'])
 if active:body=asdict(source)
 else:body=latest['body']
 if not body:return base,None
 # Reuse our existing public dataclass only; every field comes from public text.
 inferred=copy.deepcopy(source)
 if inferred is None:return base,None
 for key,value in body.items():setattr(inferred,key,copy.deepcopy(value))
 inferred.name='hypothesis:'+form;inferred.species=form;inferred.original_species='';inferred.transformed=False;inferred.temporary_ability=False;inferred.ability=inferred.base_ability='illusion';inferred.item=latest['current_item'];inferred.last_item='';inferred.tera=latest['tera_type'] or '';inferred.tera_type=latest['tera_type'] or '';inferred.original_moves={};inferred.moves={m:{'pp':None,'used':sum(e['moves'].get(m,0) for e in model['episodes'])} for m in model['evidence'].moves}
 if not active:inferred.boosts={};inferred.volatiles={}
 side.pokemon[inferred.name]=inferred
 if active:
  previous=base.appearance_before.get(foe)
  if not previous or previous[0]!=latest['name']:return base,None
  side.pokemon[latest['name']]=copy.deepcopy(previous[1]);side.active=inferred.name;view.appearance_confirmed={**base.appearance_confirmed,foe:True}
 return view,{'form':form,'refuted_entries':[e['serial'] for e in model['episodes']],'active_identity_hypothesis':active,'basis':'Finite empirical original-role support,not public identity confirmation','unknown_PP_retained':True}


class AppearanceEpisodeFloor(LivePressureMovesFloor):
 def build_world(self,tracker,request,seed):
  view,model=episode_inference_view(tracker,seed)
  if model is None:return super().build_world(tracker,request,seed)
  old_view=getattr(self,'_identity_view_cache',None);old_active=getattr(self,'_identity_cache_active',False);self._identity_view_cache=view;self._identity_cache_active=True
  try:world=super().build_world(tracker,request,seed)
  finally:self._identity_view_cache=old_view;self._identity_cache_active=old_active
  world.appearance_episode_hypothesis=model
  return world
