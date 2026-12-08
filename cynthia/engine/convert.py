"""Original schema adapter to the permitted poke-engine Python API."""
from poke_engine import State,Side,Pokemon,Move,SideConditions,VolatileStatusDurations

STATUS={'':'none','none':'none','fnt':'none','brn':'burn','slp':'sleep','frz':'freeze','par':'paralyze','psn':'poison','tox':'toxic'}
WEATHER={'':'none','none':'none','sunnyday':'sun','raindance':'rain','sandstorm':'sand','hail':'hail','snow':'snow','desolateland':'harshsun','primordialsea':'heavyrain'}
CONDITIONS={'auroraveil':'aurora_veil','craftyshield':'crafty_shield','healingwish':'healing_wish','lightscreen':'light_screen','luckychant':'lucky_chant','lunardance':'lunar_dance','matblock':'mat_block','mist':'mist','protect':'protect','quickguard':'quick_guard','reflect':'reflect','safeguard':'safeguard','spikes':'spikes','stealthrock':'stealth_rock','stickyweb':'sticky_web','tailwind':'tailwind','toxicspikes':'toxic_spikes','wideguard':'wide_guard'}
SUPPORTED=set(['substitute', 'leechseed', 'protect', 'roost', 'flashfire', 'protosynthesisatk', 'protosynthesisdef', 'protosynthesisspa', 'protosynthesisspd', 'protosynthesisspe', 'quarkdriveatk', 'quarkdrivedef', 'quarkdrivespa', 'quarkdrivespd', 'quarkdrivespe', 'glaiverush', 'charge', 'electrify', 'powder', 'tarshot', 'minimize', 'ingrain', 'aquaring', 'saltcure', 'curse', 'confusion', 'taunt', 'encore', 'disable', 'attract', 'lockedmove', 'partiallytrapped', 'slowstart', 'yawn', 'typechange', 'focusenergy', 'smackdown', 'magnetrise', 'telekinesis', 'reflect', 'laserfocus', 'powertrick', 'torment', 'noretreat', 'perish1', 'perish2', 'perish3', 'perish4', 'gastroacid', 'embargo', 'healblock', 'destinybond', 'unburden', 'stockpile', 'defensecurl'])


def load_supported(path):
    import json
    global SUPPORTED
    SUPPORTED=set(json.loads(path.read_text()))


def pokemon(frame):
    stats=frame['stats'];moves=[Move(id=m['id'],pp=max(0,int(m.get('pp',16))),disabled=bool(m.get('disabled',False))) for m in frame.get('moves',[])[:4]]
    if not moves:moves=[Move(id='struggle')]
    types=tuple(t.lower() for t in frame['types']);types=(types+('typeless',))[:2]
    base=tuple(t.lower() for t in frame.get('base_types',frame['types']));base=(base+('typeless',))[:2]
    return Pokemon(id=frame['id'],level=frame['level'],types=types,base_types=base,hp=max(0,frame['hp']),maxhp=frame['maxhp'],
        ability=frame.get('ability') or 'none',base_ability=frame.get('base_ability') or frame.get('ability') or 'none',item=frame.get('item') or 'none',
        nature=(frame.get('nature') or 'serious').lower(),evs=tuple(frame.get('evs',{}).get(k,85) for k in ('hp','atk','def','spa','spd','spe')),
        attack=stats['atk'],defense=stats['def'],special_attack=stats['spa'],special_defense=stats['spd'],speed=stats['spe'],
        status=STATUS[frame.get('status','')],rest_turns=frame.get('rest_turns',0),sleep_turns=frame.get('sleep_turns',0),
        weight_kg=frame.get('weightkg',1.),moves=moves,terastallized=bool(frame.get('terastallized')),tera_type=(frame.get('tera_type') or 'normal').lower())


def side(frame):
    active=frame['pokemon'][int(frame['active_index'])];boosts=active.get('boosts',{});raw=active.get('volatiles',{})
    volatiles=set()
    for key,details in raw.items():
        if key in {'protosynthesis','quarkdrive'} and details.get('bestStat'):key+=details['bestStat']
        if key in SUPPORTED:volatiles.add(key)
    conditions={}
    for key,value in frame.get('conditions',{}).items():
        if key in CONDITIONS:conditions[CONDITIONS[key]]=value.get('layers',1) if key in {'spikes','toxicspikes','stealthrock','stickyweb'} else value.get('duration',1) or 1
    last=frame.get('last_move','none')
    last_index=next((str(i) for i,m in enumerate(active.get('moves',[])) if m['id']==last),'none')
    return Side(pokemon=[pokemon(p) for p in frame['pokemon']],active_index=str(frame['active_index']),
        side_conditions=SideConditions(**conditions),volatile_statuses=volatiles,
        last_used_move='move:'+last_index,slow_uturn_move=bool(frame.get('slow_uturn_move')),
        baton_passing=bool(frame.get('baton_passing')),shed_tailing=bool(frame.get('shed_tailing')),
        substitute_health=raw.get('substitute',{}).get('hp',0),
        attack_boost=boosts.get('atk',0),defense_boost=boosts.get('def',0),special_attack_boost=boosts.get('spa',0),
        special_defense_boost=boosts.get('spd',0),speed_boost=boosts.get('spe',0),accuracy_boost=boosts.get('accuracy',0),evasion_boost=boosts.get('evasion',0),
        force_switch=bool(frame.get('force_switch')),force_trapped=bool(active.get('trapped')),
        volatile_status_durations=VolatileStatusDurations(**{k:max(0,int(raw[k].get('duration',1) or 1)) for k in ('confusion','encore','lockedmove','slowstart','taunt','yawn') if k in raw}))


def convert(frame):
    return State(side_one=side(frame['sides'][0]),side_two=side(frame['sides'][1]),weather=WEATHER.get(frame.get('weather',''),'none'),
        weather_turns_remaining=frame.get('weather_turns',0),terrain=frame.get('terrain') or 'none',terrain_turns_remaining=frame.get('terrain_turns',0),
        trick_room=bool(frame.get('trickroom')),trick_room_turns_remaining=frame.get('trickroom_turns',0))
