"""Sample native-engine worlds from public observations and our private request.

No simulator truth, replay identifier, or opponent private request is accepted.
"""
import copy
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import random
from types import SimpleNamespace
from cynthia.battle.tracker import to_id,condition
from cynthia.beliefs.model import Beliefs,Evidence
from cynthia.beliefs.evidence import original_set_evidence

ROOT=Path(__file__).resolve().parents[2]

@lru_cache(maxsize=1)
def catalogs():
    return (json.loads((ROOT/'data/dex_engine.json').read_text()),json.loads((ROOT/'data/dex_gen9.json').read_text()))

@lru_cache(maxsize=1)
def priors():return Beliefs.load(ROOT/'data/sets_gen9.json')

def canonical(species):
    b=priors();engine,_=catalogs();key=to_id(species);key=engine.get('cosmeticAliases',{}).get(key,key)
    if key in b.data['species']:return key
    record=engine['species'].get(key,{})
    for value in (record.get('battleOnly'),record.get('changesFrom'),record.get('baseSpecies')):
        for name in value if isinstance(value,list) else [value] if value else []:
            if to_id(name) in b.data['species']:return to_id(name)
    return key

def stats_for(set_data,species=None):
    engine,_=catalogs();key=to_id(species or set_data['species']);key=engine.get('cosmeticAliases',{}).get(key,key);info=engine['species'].get(key)
    if not info:raise ValueError('Unknown public species: '+str(species or set_data['species']))
    level=int(set_data.get('level',100));evs=set_data.get('evs',{});ivs=set_data.get('ivs',{})
    result={};nature=engine['natures'].get(to_id(set_data.get('nature','serious')), {})
    for stat,base in info['baseStats'].items():
        value=((2*base+ivs.get(stat,31)+evs.get(stat,85)//4)*level)//100
        if stat=='hp':value=1 if to_id(species or set_data['species'])=='shedinja' else value+level+10
        else:
            value+=5
            if nature.get('plus')==stat:value=value*11//10
            if nature.get('minus')==stat:value=value*9//10
        result[stat]=value
    return result

def blank():
    return {'id':'none','level':100,'types':['Normal'],'base_types':['Normal'],'hp':0,'maxhp':1,
            'stats':{k:1 for k in ('atk','def','spa','spd','spe')},'moves':[],'ability':'none','item':'none'}

def effective_mon(side,name):
    mon=side.pokemon[name]
    if name!=side.active and mon.hp is None:
        history=[h['observations'] for h in side.identity_history if h['apparent_name']==name]
        if history:return SimpleNamespace(**history[-1])
    return mon

def mon_frame(mon,candidate,*,own_data=None,active_moves=None,current_item_known=False,current_ability_known=False,latent=False,transformed_stats=None):
    engine,dex=catalogs();candidate=copy.deepcopy(candidate)
    species=mon.species or candidate['species']
    if latent:species=candidate['species']
    # A transformed combatant keeps its original identity in the native state;
    # copied typing, ability, moves and explicit stats are projected separately.
    underlying=mon.original_species if mon.transformed and mon.original_species else species
    native_id=to_id(underlying);native_id=engine.get('cosmeticAliases',{}).get(native_id,native_id)
    info=engine['species'].get(native_id,engine['species'].get(to_id(candidate['species'])))
    values=stats_for(candidate,candidate['species'] if mon.transformed else species)
    level=mon.level if own_data is not None else candidate.get('level',mon.level)
    if own_data is not None:
        candidate['level']=level
        hp_value,maximum,_=condition(own_data['condition'])
        maximum=mon.maxhp or mon.base_maxhp or (maximum if '/' in own_data['condition'] else values['hp'])
        values.update(own_data.get('stats') or mon.stats)
    else:
        maximum=values['hp'];hp_value=maximum if mon.hp is None else max(0,min(maximum,math.ceil(mon.hp*maximum/max(1,mon.maxhp or 100))))
    if mon.transformed:values.update(mon.stats or transformed_stats or {})
    types=list(info['types']);base_types=list(types)
    changed=mon.volatiles.get('typechange',{}).get('details',[])
    if changed and changed[0] and not changed[0].startswith('['):types=changed[0].split('/')
    raw_moves=active_moves if active_moves is not None else None
    if raw_moves is None:
        ids=list(mon.moves) if mon.transformed else candidate['moves']
        raw_moves=[{'id':m,'pp':mon.moves.get(m,{}).get('pp') if mon.moves.get(m,{}).get('pp') is not None else int(dex['moves'].get(m,{}).get('pp',10)*8/5),'disabled':False} for m in ids]
    item=mon.item if current_item_known and mon.item is not None else candidate.get('item','')
    ability=mon.ability if current_ability_known and mon.ability is not None else candidate.get('ability','')
    volatiles=copy.deepcopy(mon.volatiles)
    for key in ('protosynthesis','quarkdrive'):
        if key in volatiles:
            detail=volatiles[key].get('details',[])
            if detail:volatiles[key]['bestStat']={'attack':'atk','defense':'def','specialattack':'spa','specialdefense':'spd','speed':'spe'}.get(to_id(detail[0]),to_id(detail[0]))
    return {'id':native_id,'name':mon.name,'level':int(level),'types':types,'base_types':base_types,'hp':hp_value,'maxhp':maximum,
            'stats':{k:int(values[k]) for k in ('atk','def','spa','spd','spe')},'moves':raw_moves[:4],
            'ability':ability,'base_ability':mon.base_ability or candidate.get('ability',ability),'item':item,
            'nature':candidate.get('nature','Serious'),'evs':candidate.get('evs',{}),'weightkg':info.get('weightkg',1),
            'status':mon.status,'boosts':copy.deepcopy(mon.boosts),'volatiles':volatiles,
            'tera_type':(own_data or {}).get('teraType') or (candidate.get('tera_type','Normal') if latent else mon.tera_type or candidate.get('tera_type','Normal')),
            'terastallized':False if latent else bool((own_data or {}).get('terastallized') or mon.tera),'trapped':False}

def side_frame(side,pokemon,active,last_move,force=False,slow=False):
    conditions={};clay=any(p.get('item')=='lightclay' for p in pokemon)
    for key,layers in side.conditions.items():
        duration=(8 if clay else 5) if key in {'reflect','lightscreen','auroraveil'} else 4 if key=='tailwind' else 5
        conditions[key]={'layers':layers,'duration':max(1,duration)}
    result={'pokemon':pokemon+[blank() for _ in range(6-len(pokemon))],'active_index':active,'conditions':conditions,
            'force_switch':force,'slow_uturn_move':slow,'last_move':last_move or 'none','baton_passing':force and last_move=='batonpass','shed_tailing':force and last_move=='shedtail'}
    if side.tera_used and not any(p.get('terastallized') for p in pokemon):
        marker=next((p for p in pokemon if p['hp']==0),pokemon[active]);marker['terastallized']=True
    return result

@dataclass
class World:
    frame:dict
    seed:int
    own_switches:dict
    conditional_history:bool=False
    sampled_sets:list|None=None


def sample_world(tracker,request,seed,opponent_team=None):
    rng=random.Random(seed);b=priors();engine,dex=catalogs();own_side=tracker.sides[tracker.own]
    foe_id='p2' if tracker.own=='p1' else 'p1';foe_side=tracker.sides[foe_id]
    if not foe_side.active or foe_side.active not in foe_side.pokemon:raise ValueError('No public opponent active')
    own=[];own_active=None;switches={}
    for i,data in enumerate(request['side']['pokemon']):
        name=data['ident'].split(': ',1)[-1];mon=own_side.pokemon[name]
        key=canonical(data['details'].split(',')[0]);entries=b.data['species'].get(key,{}).get('sets',[])
        move_ids=set(data.get('moves',[]));matching=[c for c in entries if set(c['moves'])==move_ids]
        candidate=copy.deepcopy(max(matching or entries,key=lambda c:c['count'])) if entries else {'species':data['details'].split(',')[0],'moves':list(move_ids),'level':mon.level,'evs':{},'ivs':{},'ability':data.get('baseAbility',''),'item':data.get('item','')}
        candidate['level']=mon.level
        moves=(request.get('active') or [{}])[0].get('moves',[]) if data.get('active') and request.get('active') else None
        frame=mon_frame(mon,candidate,own_data=data,active_moves=moves,current_item_known=True,current_ability_known=True)
        if data.get('active'):
            own_active=i;frame['trapped']=bool((request.get('active') or [{}])[0].get('trapped'))
        else:switches.setdefault(to_id(frame['id']),i+1)
        own.append(frame)
    if own_active is None:raise ValueError('No own active in private request')
    profiles={};revealed={};active_name=foe_side.active
    for name in foe_side.pokemon:
        mon=effective_mon(foe_side,name);key=canonical(mon.original_species if mon.transformed and mon.original_species else mon.species or name)
        if key not in b.data['species']:continue
        profiles[key]=mon
        if name==active_name:
            conditional=copy.copy(tracker);conditional.appearance_confirmed={**tracker.appearance_confirmed,foe_id:True}
            revealed[key]=original_set_evidence(conditional,foe_id,name)
        else:
            conditional=copy.copy(tracker);conditional.sides=dict(tracker.sides);conditional_side=copy.copy(foe_side);conditional_side.pokemon={**foe_side.pokemon,name:mon};conditional.sides[foe_id]=conditional_side
            revealed[key]=original_set_evidence(conditional,foe_id,name)
    active_mon=foe_side.pokemon[active_name]
    active_key=canonical(active_mon.original_species if active_mon.transformed and active_mon.original_species else active_mon.species or active_name)
    latent_key=None;latent=False
    if not active_mon.transformed and not tracker.appearance_confirmed.get(foe_id,False) and not b.posterior(active_key,revealed.get(active_key)):
        observed=set(getattr(tracker,'appearance_moves',{}).get(foe_id,{}))-{'struggle'}
        possibilities=[key for key in ('zoroark','zoroarkhisui') if b.posterior(key,Evidence(moves=observed))]
        if possibilities:
            latent_key=rng.choices(possibilities,weights=[b.data['species'][key]['count'] for key in possibilities],k=1)[0]
            revealed[active_key]=original_set_evidence(tracker,foe_id,active_name)
            revealed[latent_key]=Evidence(moves=observed);latent=True
    team=copy.deepcopy(opponent_team) if opponent_team is not None else b.sample_team(revealed,rng)
    foe=[];foe_active=None
    for candidate in team:
        key=canonical(candidate['species']);mon=profiles.get(key)
        is_active=(latent and key==latent_key) or (not latent and key==active_key)
        if is_active:mon=active_mon
        if mon is None:
            mon=SimpleNamespace(name='sample:'+key,species=candidate['species'],level=candidate['level'],hp=None,maxhp=None,base_maxhp=None,status='',boosts={},volatiles={},moves={},ability=None,base_ability=None,item=None,tera='',tera_type='',transformed=False,original_species='',stats={})
        if latent and key==active_key:
            before=tracker.appearance_before.get(foe_id)
            if before and before[0]==active_name:mon=before[1]
        current_known=bool(is_active and (tracker.appearance_confirmed.get(foe_id,False) or mon.temporary_ability or mon.transformed)) if hasattr(mon,'temporary_ability') else False
        item_known=current_known or (is_active and 'item' in getattr(tracker,'appearance_reveals',{}).get(foe_id,set()))
        source=next((m for m in own_side.pokemon.values() if to_id(m.species)==to_id(mon.species)),None) if mon.transformed else None
        frame=mon_frame(mon,candidate,current_item_known=item_known,current_ability_known=current_known,latent=latent and is_active,transformed_stats=source.stats if source else None)
        if is_active:foe_active=len(foe)
        foe.append(frame)
    if foe_active is None:raise ValueError('Sample omitted public active species')
    # Duration estimates use public start times, not hidden simulator counters.
    last=getattr(tracker,'last_move',{});order=getattr(tracker,'turn_moves',[])
    force=any(request.get('forceSwitch',[]));slow=force and own[own_active]['hp']>0 and foe_id in order and tracker.own in order and order.index(foe_id)<order.index(tracker.own)
    left=side_frame(own_side,own,own_active,last.get(tracker.own,''),force,slow)
    right=side_frame(foe_side,foe,foe_active,last.get(foe_id,''),foe[foe_active]['hp']==0)
    for sid,source in ((left,own_side),(right,foe_side)):
        for key,value in sid['conditions'].items():value['duration']=max(1,value['duration']-(tracker.turn-source.condition_since.get(key,tracker.turn)))
    terrain_since=tracker.field.get(tracker.terrain,{}).get('since',tracker.turn)
    frame={'sides':[left,right],'weather':tracker.weather,'weather_turns':max(1,5-getattr(tracker,'weather_turns_elapsed',max(0,tracker.turn-max(1,getattr(tracker,'weather_since',tracker.turn))))) if tracker.weather else 0,
           'terrain':tracker.terrain,'terrain_turns':max(1,5-(tracker.turn-terrain_since)) if tracker.terrain else 0,
           'trickroom':'trickroom' in tracker.field,'trickroom_turns':max(1,5-(tracker.turn-tracker.field.get('trickroom',{}).get('since',tracker.turn)))}
    return World(frame,seed,switches,conditional_history=True,sampled_sets=copy.deepcopy(team))
