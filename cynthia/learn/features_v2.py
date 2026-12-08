"""Public matchup features and conservative generated-set posterior summaries."""
from functools import lru_cache
import json
import math
from pathlib import Path
import numpy as np
from cynthia.battle.tracker import to_id,condition
from cynthia.beliefs.model import Beliefs
from cynthia.beliefs.evidence import original_set_evidence
from .features import features as features_v1

STATE_DIM=256
ACTION_DIM=64
MAX_ACTIONS=20
ROOT=Path(__file__).resolve().parents[2]

@lru_cache(maxsize=1)
def catalog():return json.loads((ROOT/'data/dex_features_v2.json').read_text())

@lru_cache(maxsize=1)
def beliefs():return Beliefs.load(ROOT/'data/sets_gen9.json')

@lru_cache(maxsize=8192)
def posterior(species,moves,item,ability,tera):
    from cynthia.beliefs.model import Evidence
    b=beliefs();rows=b.posterior(species,Evidence(moves=set(moves),item=item,ability=ability,tera_type=tera))
    contradiction=not rows and bool(b.data['species'].get(species))
    return (rows or b.posterior(species)),contradiction

def ordered(side):
    mons=list(side.pokemon.values())
    if side.active in side.pokemon:mons=[side.pokemon[side.active]]+[m for m in mons if m.name!=side.active]
    return mons[:6]

def stage(n):return (2+max(0,n))/(2+max(0,-n))

def effectiveness(move_type,types,dex):
    out=1.
    for target in types:out*={0:1,1:2,2:.5,3:0}.get(dex['types'].get(target,{}).get(move_type),1)
    return out

def hp(mon):return mon.hp/max(1,mon.maxhp or 100) if mon and mon.hp is not None else -1.

def features(tracker,request,actions,dex):
    original,old_actions,mask=features_v1(tracker,request,actions,dex)
    state=np.zeros(STATE_DIM,dtype=np.float32);state[:128]=original
    candidate=np.zeros((MAX_ACTIONS,ACTION_DIM),dtype=np.float32);candidate[:,:32]=old_actions
    ours=tracker.sides[tracker.own];other_id='p2' if tracker.own=='p1' else 'p1';opponents=tracker.sides[other_id]
    own=ours.pokemon.get(ours.active);foe=opponents.pokemon.get(opponents.active)
    rows_active=[];extras=catalog()
    for i,mon in enumerate(ordered(opponents)):
        if hasattr(tracker,'appearance_confirmed'):e=original_set_evidence(tracker,other_id,mon.name)
        else:
            from cynthia.beliefs.model import Evidence
            e=Evidence()  # Missing public identity history is treated as uncertainty.
        rows,contradiction=posterior(to_id(mon.original_species if mon.transformed and mon.original_species else mon.species),tuple(sorted(e.moves)),e.item,e.ability,e.tera_type)
        if mon.name==opponents.active:rows_active=rows
        if not rows:
            state[128+i*12+11]=contradiction;continue
        weights=[w for _,w in rows];base=128+i*12
        state[base]=min(len(rows),64)/64;state[base+1]=-sum(w*math.log(max(w,1e-12)) for w in weights)/max(1,math.log(max(2,len(rows))))
        state[base+2]=max(weights)
        groups=[{'choicescarf'},{'lifeorb'},{'leftovers','blacksludge'},{'assaultvest'},{'eviolite'},{'choiceband','choicespecs'},{'heavydutyboots'}]
        for j,items in enumerate(groups,3):state[base+j]=sum(w for c,w in rows if c['item'] in items)
        state[base+10]=sum(w*c.get('speed',200) for c,w in rows)/500;state[base+11]=contradiction
    own_data=dex['species'].get(to_id(own.species if own else ''),{});foe_data=dex['species'].get(to_id(foe.species if foe else ''),{})
    own_types=own_data.get('types',[]);foe_types=[foe.tera] if foe and foe.tera else foe_data.get('types',[])
    own_stats=own.stats if own else {};own_boosts=own.boosts if own else {};foe_boosts=foe.boosts if foe else {}
    for i,key in enumerate(('atk','def','spa','spd','spe')):state[200+i]=own_stats.get(key,100)*stage(own_boosts.get(key,0))/500
    state[205]=hp(own);state[206]=hp(foe);state[207]=(own.level if own else 100)/100
    item=own.item if own else ''
    item_groups=[{'choicescarf'},{'choiceband','choicespecs'},{'lifeorb'},{'leftovers','blacksludge'},{'heavydutyboots'},{'assaultvest'},{'sitrusberry','figyberry'},{''}]
    for i,group in enumerate(item_groups):state[208+i]=item in group
    weathers=['','sunnyday','raindance','sandstorm','snow','hail','desolateland','primordialsea']
    terrains=['','electricterrain','grassyterrain','psychicterrain','mistyterrain']
    for i,key in enumerate(weathers):state[216+i]=tracker.weather==key
    for i,key in enumerate(terrains):state[224+i]=tracker.terrain==key
    state[229]='trickroom' in tracker.field
    for sidx,side in enumerate((ours,opponents)):
        for i,key in enumerate(('stealthrock','spikes','toxicspikes','stickyweb','reflect','lightscreen','auroraveil')):state[230+sidx*7+i]=side.conditions.get(key,0)/3
    state[244]=bool(own and own.status);state[245]=bool(foe and foe.status)
    state[246]=bool(own and own.tera);state[247]=bool(foe and foe.tera)
    expected_speed=sum(w*c.get('speed',200) for c,w in rows_active) if rows_active else 200
    current_known=bool(foe and (getattr(tracker,'appearance_confirmed',{}).get(other_id) or foe.temporary_ability or foe.transformed))
    def ability_probability(names):
        if current_known and foe.ability is not None:return float(foe.ability in names)
        return sum(w for c,w in rows_active if c['ability'] in names)
    def item_probability(names):
        if current_known and foe.item is not None:return float(foe.item in names)
        return sum(w for c,w in rows_active if c['item'] in names)
    immune={'Ground':{'levitate','eartheater'},'Water':{'waterabsorb','stormdrain','dryskin'},'Electric':{'voltabsorb','motordrive','lightningrod'},'Fire':{'flashfire','wellbakedbody'},'Grass':{'sapsipper'}}
    active_request=(request.get('active') or [{}])[0] or {}
    for index,action in enumerate(actions):
        vector=candidate[index];vector[35]=hp(own);vector[36]=hp(foe);vector[54]=expected_speed/500
        vector[55]=bool(own and own.status);vector[56]=bool(foe and foe.status)
        vector[62]=active_request.get('maybeTrapped',False)
        if action.move_id:
            move=dex['moves'].get(action.move_id,{});extra=extras['moves'].get(action.move_id,{})
            move_type=move.get('type','Normal');category=move.get('category','Status')
            tera=own.tera_type if own and (own.tera or 'terastallize' in action.command) else ''
            power=move.get('basePower',0) or 0
            if action.move_id=='terablast' and tera:
                move_type=tera;category='Physical' if own_stats.get('atk',0)*stage(own_boosts.get('atk',0))>own_stats.get('spa',0)*stage(own_boosts.get('spa',0)) else 'Special'
            elif action.move_id=='ivycudgel':move_type={'ogerponwellspring':'Water','ogerponhearthflame':'Fire','ogerponcornerstone':'Rock'}.get(to_id(own.species if own else ''),'Grass')
            elif action.move_id=='weatherball' and tracker.weather:
                move_type={'sunnyday':'Fire','desolateland':'Fire','raindance':'Water','primordialsea':'Water','sandstorm':'Rock','hail':'Ice','snow':'Ice'}.get(tracker.weather,move_type);power=100
            elif action.move_id=='acrobatics' and own and not own.item:power*=2
            elif action.move_id in {'grassknot','lowkick'}:
                weight=foe_data.get('weightkg',100);power=20+20*sum(weight>=x for x in (10,25,50,100,200))
            mult=effectiveness(move_type,foe_types,dex);stab=1.5 if move_type in own_types else 1.
            if move_type==tera:stab=2. if move_type in own_types else 1.5
            attack_key='def' if action.move_id=='bodypress' else 'atk' if category=='Physical' else 'spa';defense_key='def' if category=='Physical' or action.move_id in {'psyshock','psystrike','secretsword'} else 'spd'
            attack=own_stats.get(attack_key,100)*stage(own_boosts.get(attack_key,0))
            defense=(int((2*foe_data.get('baseStats',{}).get(defense_key,80)+52)*(foe.level if foe else 80)/100)+5)*stage(foe_boosts.get(defense_key,0))
            if category=='Special':defense*=1+.5*item_probability({'assaultvest'})
            defense*=1+.5*item_probability({'eviolite'})
            if category=='Physical' and own and own.status=='brn' and own.ability!='guts':attack*=.5
            if own and (own.item=='choiceband' and category=='Physical' or own.item=='choicespecs' and category=='Special'):attack*=1.5
            if own and own.ability in {'hugepower','purepower'} and category=='Physical':attack*=2
            if own and own.ability=='guts' and own.status and category=='Physical':attack*=1.5
            prob_immune=ability_probability(immune.get(move_type,set()))
            if extra.get('flags',{}).get('sound'):prob_immune=max(prob_immune,ability_probability({'soundproof'}))
            if own and own.ability in {'moldbreaker','teravolt','turboblaze'}:prob_immune=0.
            acc=move.get('accuracy',100);acc=1 if acc is True else (acc or 100)/100
            hits=move.get('multihit') or 1
            if isinstance(hits,list):hits=sum(hits)/2
            proxy=power*hits*stab*mult*attack/max(1,defense)*acc*(1-prob_immune)
            vector[32]=math.log2(mult)/4 if mult else -1.;vector[33]=stab/2;vector[34]=math.log1p(max(0,proxy))/8
            slot=int(action.command.split()[1])-1;request_move=(active_request.get('moves') or [{}])[slot]
            vector[37]=request_move.get('pp',0)/max(1,request_move.get('maxpp',64));vector[38]=move_type==(own.tera_type if own else '')
            vector[39]=category=='Physical';healing=extra.get('heal') or [int(bool(extra.get('flags',{}).get('heal'))),2];vector[40]=healing[0]/healing[1]
            drain=extra.get('drain') or [0,1];vector[41]=drain[0]/drain[1]
            boosts=extra.get('selfBoosts') or (extra.get('boosts') if move.get('target')=='self' else {}) or {}
            vector[42]=sum(max(0,x) for x in boosts.values())/6
            vector[43]=sum(max(0,-x) for x in (extra.get('boosts') or {}).values())/6
            vector[44]=extra.get('sideCondition') in {'stealthrock','spikes','toxicspikes','stickyweb'};vector[45]=bool(extra.get('status'))
            vector[46]=bool(extra.get('selfSwitch'));vector[47]=bool(extra.get('forceSwitch'));vector[48]=prob_immune
            vector[49]=ability_probability({'furcoat'} if category=='Physical' else {'icescales'})
            vector[50]=bool(own and own.ability in {'moldbreaker','teravolt','turboblaze'});vector[51]=attack/500;vector[52]=defense/500
            vector[53]=own_stats.get('spe',100)*stage(own_boosts.get('spe',0))/500
        elif action.command.startswith('switch '):
            mon=request['side']['pokemon'][int(action.command.split()[1])-1];species=dex['species'].get(to_id(mon['details'].split(',')[0]),{})
            types=species.get('types',[]);ability=to_id(mon.get('ability',mon.get('baseAbility','')));held=to_id(mon.get('item',''))
            hazard=0.
            if held!='heavydutyboots':
                if ours.conditions.get('stealthrock'):hazard+=effectiveness('Rock',types,dex)/8
                if 'Flying' not in types and ability!='levitate':hazard+={0:0,1:.125,2:1/6,3:.25}.get(ours.conditions.get('spikes',0),.25)
            vector[57]=hazard;vector[58]=max((effectiveness(kind,types,dex) for kind in foe_types),default=1)/4
            vector[59]=max((effectiveness(dex['moves'].get(m,{}).get('type','Normal'),foe_types,dex) for m in mon.get('moves',[])),default=1)/4
            vector[60]=ability=='regenerator';vector[61]=ability=='naturalcure'
    if not np.isfinite(state).all() or not np.isfinite(candidate).all():raise ValueError('Nonfinite public features')
    return state,candidate,mask
