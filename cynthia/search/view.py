"""Hypothetical player views from sampled native states; never simulator truth.

Each network sees its sampled private team and only public opponent information.
This approximation does not infer item/ability revelations from every instruction.
"""
import copy
import math
from cynthia.battle.tracker import Tracker,Pokemon,to_id
from cynthia.engine.convert import STATUS,CONDITIONS,WEATHER
from cynthia.engine.worlds import canonical,catalogs

INVERSE_STATUS={v:k for k,v in STATUS.items() if k not in ('fnt','none')}
INVERSE_WEATHER={v:k for k,v in WEATHER.items() if k!='none'}
BOOSTS={'atk':'attack_boost','def':'defense_boost','spa':'special_attack_boost','spd':'special_defense_boost','spe':'speed_boost','accuracy':'accuracy_boost','evasion':'evasion_boost'}


def public_knowledge(tracker,own):
    result=[]
    for sid in (own,'p2' if own=='p1' else 'p1'):
        by_species={}
        for mon in tracker.sides[sid].pokemon.values():
            if mon.species:by_species[canonical(mon.species)]=copy.deepcopy(mon)
        result.append(by_species)
    return result


def native_view(state,index,known):
    sides=[state.side_one,state.side_two];tracker=Tracker('p1' if index==0 else 'p2');request={'side':{'pokemon':[]}}
    dex,_=catalogs()
    for side_index,side in enumerate(sides):
        sid='p'+str(side_index+1);own=side_index==index;active=int(side.active_index)
        target=tracker.sides[sid];target.tera_used=any(p.terastallized for p in side.pokemon)
        target.conditions={k:getattr(side.side_conditions,v) for k,v in CONDITIONS.items() if getattr(side.side_conditions,v,0)>0}
        for i,p in enumerate(side.pokemon):
            if to_id(p.id)=='none':continue
            old=known[side_index].get(canonical(p.id));is_active=i==active
            if not own and old is None and not is_active:continue
            name=p.id;display=dex['species'].get(p.id,{}).get('name',p.id)
            mon=Pokemon(name,species=display,level=p.level)
            mon.hp=p.hp if own else math.ceil(100*p.hp/max(1,p.maxhp));mon.maxhp=p.maxhp if own else 100
            mon.base_maxhp=mon.maxhp;mon.exact_hp=own;mon.status=INVERSE_STATUS.get(p.status,'')
            if own:
                mon.item='' if p.item=='none' else p.item;mon.ability='' if p.ability=='none' else p.ability;mon.base_ability=p.base_ability
                mon.stats={k:getattr(p,v) for k,v in {'atk':'attack','def':'defense','spa':'special_attack','spd':'special_defense','spe':'speed'}.items()}
                mon.moves={m.id:{'pp':m.pp,'maxpp':m.pp} for m in p.moves if to_id(m.id)!='none'}
                mon.tera_type=p.tera_type
            elif old is not None:
                mon.item=old.item if p.item!='none' else '' if old.item is not None else None
                mon.ability=old.ability;mon.base_ability=old.base_ability;mon.moves=copy.deepcopy(old.moves);mon.tera_type=old.tera_type
            mon.tera=p.tera_type if p.terastallized else ''
            if is_active:
                target.active=name;mon.boosts={k:getattr(side,v) for k,v in BOOSTS.items() if getattr(side,v)}
                mon.volatiles={v:{} for v in side.volatile_statuses}
            target.pokemon[name]=mon
            if own:
                condition=f'{p.hp}/{p.maxhp}'+(' '+mon.status if mon.status else '') if p.hp else '0 fnt'
                request['side']['pokemon'].append({'ident':sid+': '+name,'details':display+', L'+str(p.level),'condition':condition,'active':is_active,
                    'stats':dict(mon.stats),'moves':list(mon.moves),'item':mon.item,'ability':mon.ability,'baseAbility':mon.base_ability,'teraType':p.tera_type,'terastallized':p.tera_type if p.terastallized else ''})
        if own:
            current=side.pokemon[active]
            if side.force_switch or current.hp==0:request['forceSwitch']=[True]
            else:
                moves=[{'id':m.id,'pp':m.pp,'disabled':m.disabled} for m in current.moves if to_id(m.id)!='none']
                request['active']=[{'moves':moves,'trapped':side.force_trapped}]
                if not target.tera_used:request['active'][0]['canTerastallize']=current.tera_type
    tracker.weather=INVERSE_WEATHER.get(state.weather,'');tracker.terrain=state.terrain if state.terrain!='none' else ''
    if state.trick_room:tracker.field['trickroom']={'since':0}
    tracker.request=request
    return tracker,request
