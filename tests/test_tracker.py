import pytest
from cynthia.battle.tracker import Tracker


def tracker():
    t=Tracker('p1');t.feed('|switch|p1a: Miraidon|Miraidon, L80|300/300\n|switch|p2a: Pikachu|Pikachu, L90, M|100/100')
    return t


@pytest.mark.parametrize('event,field,expected',[
 ('|-damage|p2a: Pikachu|48/100 par','hp',48),
 ('|-heal|p2a: Pikachu|75/100','hp',75),
 ('|-status|p2a: Pikachu|brn','status','brn'),
 ('|-item|p2a: Pikachu|Light Ball','item','lightball'),
 ('|-enditem|p2a: Pikachu|Light Ball','item',''),
 ('|-ability|p2a: Pikachu|Static','ability','static'),
 ('|-terastallize|p2a: Pikachu|Flying','tera','Flying'),
 ('|faint|p2a: Pikachu','hp',0),
 ('|detailschange|p2a: Pikachu|Raichu, L90','species','Raichu'),
])
def test_protocol_properties(event,field,expected):
    t=tracker();t.line(event);assert getattr(t.mon('p2a: Pikachu'),field)==expected


def test_boosts_fields_and_switch_reset():
    t=tracker();t.feed('|-boost|p2a: Pikachu|atk|2\n|-unboost|p2a: Pikachu|def|1\n|-invertboost|p2a: Pikachu')
    assert t.mon('p2a: Pikachu').boosts=={'atk':-2,'def':1}
    t.feed('|-clearnegativeboost|p2a: Pikachu\n|-sidestart|p2: opp|Spikes\n|-sidestart|p2: opp|Spikes\n|-weather|RainDance\n|-fieldstart|move: Trick Room')
    assert t.sides['p2'].conditions=={'spikes':2}
    assert t.weather=='raindance' and 'trickroom' in t.field
    t.line('|switch|p2a: Eevee|Eevee, L90|100/100')
    assert t.mon('p2a: Pikachu').boosts=={}


def test_illusion_reassignment():
    t=tracker();t.feed('|move|p2a: Pikachu|Night Daze|p1a: Miraidon\n|replace|p2a: Zoroark|Zoroark, L80|75/100')
    assert 'nightdaze' in t.mon('p2a: Zoroark').moves
    assert not t.mon('p2a: Pikachu').moves
    assert t.sides['p2'].active=='Zoroark'


def test_private_request_does_not_reveal_opponent():
    t=tracker();t.update_request({'side':{'pokemon':[{'ident':'p1: Miraidon','details':'Miraidon, L80','condition':'250/300','active':True,'item':'choicespecs'}]}})
    assert t.mon('p1a: Miraidon').item=='choicespecs'
    assert t.mon('p2a: Pikachu').item is None


def test_replace_without_health_keeps_health():
    t=tracker();t.feed('|-damage|p2a: Pikachu|75/100\n|replace|p2a: Zoroark|Zoroark-Hisui, L80, M')
    assert t.mon('p2a: Zoroark').hp==75


def test_colored_hp_denominator():
    t=tracker();t.line('|-damage|p2a: Pikachu|50/100g')
    assert t.mon('p2a: Pikachu').hp==50


def test_private_roster_ignores_public_illusion_alias():
    t=Tracker('p1');t.aliases[('p1','Pikachu')]='Zoroark'
    t.update_request({'side':{'pokemon':[
        {'ident':'p1: Zoroark','details':'Zoroark, L80','condition':'50/250','active':True},
        {'ident':'p1: Pikachu','details':'Pikachu, L90','condition':'100/200','active':False}]}})
    assert t.sides['p1'].pokemon['Zoroark'].hp==50
    assert t.sides['p1'].pokemon['Pikachu'].hp==100


def test_illusion_restores_disguised_roster_item_and_moves():
    t=tracker();t.line('|-ability|p2a: Pikachu|Static');t.mon('p2a: Pikachu').item='lightball';t.mon('p2a: Pikachu').moves={'thunderbolt':{'used':1}}
    t.feed('|switch|p2a: Eevee|Eevee, L90|100/100\n|switch|p2a: Pikachu|Pikachu, L80|100/100\n|move|p2a: Pikachu|Night Daze|p1a: Miraidon\n|-damage|p2a: Pikachu|90/100|[from] item: Life Orb\n|replace|p2a: Zoroark|Zoroark, L80')
    assert t.mon('p2a: Pikachu').item=='lightball'
    assert set(t.mon('p2a: Pikachu').moves)=={'thunderbolt'}
    assert t.mon('p2a: Zoroark').item=='lifeorb'
    assert set(t.mon('p2a: Zoroark').moves)=={'nightdaze'}


def test_imposter_copies_known_target_ability_and_resets():
    t=tracker();t.mon('p1a: Miraidon').ability='hadronengine'
    t.feed('|switch|p2a: Ditto|Ditto, L90|100/100\n|-transform|p2a: Ditto|p1a: Miraidon|[from] ability: Imposter')
    assert t.mon('p2a: Ditto').ability=='hadronengine'
    t.line('|switch|p2a: Pikachu|Pikachu, L90|100/100')
    assert t.mon('p2a: Ditto').ability=='imposter'


def test_consumed_berry_is_not_restored_by_heal_annotation():
    t=tracker();t.feed('|-enditem|p2a: Pikachu|Sitrus Berry|[eat]\n|-heal|p2a: Pikachu|75/100|[from] item: Sitrus Berry')
    assert t.mon('p2a: Pikachu').item==''
    assert t.mon('p2a: Pikachu').last_item=='sitrusberry'


def test_unconfirmed_appearance_revelations_remain_conditional():
    t=tracker();t.feed('|-damage|p2a: Pikachu|90/100|[from] item: Life Orb\n|switch|p2a: Eevee|Eevee, L90|100/100')
    assert t.mon('p2a: Pikachu').item is None
    assert t.sides['p2'].identity_history[-1]['observations']['item']=='lifeorb'


def test_as_one_component_names_are_one_native_ability():
    t=Tracker('p1');t.feed('|switch|p2a: Calyrex|Calyrex-Shadow, L65|100/100\n|-ability|p2a: Calyrex|As One\n|-ability|p2a: Calyrex|Unnerve')
    assert t.mon('p2a: Calyrex').ability=='asonespectrier'


def test_ambiguous_persistent_item_change_invalidates_old_certainty():
    t=tracker();t.line('|-ability|p2a: Pikachu|Static');t.mon('p2a: Pikachu').item='lightball'
    t.feed('|switch|p2a: Eevee|Eevee, L90|100/100\n|switch|p2a: Pikachu|Pikachu, L90|100/100\n|-enditem|p2a: Pikachu|Light Ball|[from] move: Knock Off\n|switch|p2a: Eevee|Eevee, L90|100/100')
    assert t.mon('p2a: Pikachu').item is None


def test_failed_sucker_punch_still_pays_pressure_without_target_token():
    t=Tracker('p1');t.feed('|switch|p1a: Spiritomb|Spiritomb, L85|200/200\n|switch|p2a: Vespiquen|Vespiquen, L85|100/100\n|-ability|p2a: Vespiquen|Pressure')
    t.move_data={'suckerpunch':{'pp':5,'target':'normal'}}
    t.mon('p1a: Spiritomb').moves={'suckerpunch':{'pp':8}}
    t.line('|move|p1a: Spiritomb|Sucker Punch||[still]')
    assert t.mon('p1a: Spiritomb').moves['suckerpunch']['pp']==6


def test_formechange_without_level_retains_known_level():
    t=Tracker('p1');t.feed('|switch|p2a: Morpeko|Morpeko, L88|100/100\n|-formechange|p2a: Morpeko|Morpeko-Hangry')
    assert t.mon('p2a: Morpeko').level==88


def test_leppa_berry_restores_revival_blessing_to_its_maximum():
    t=tracker();t.move_data={'revivalblessing':{'pp':1,'target':'self'}}
    t.mon('p1a: Miraidon').moves={'revivalblessing':{'pp':0,'maxpp':1}}
    t.line('|-activate|p1a: Miraidon|item: Leppa Berry|Revival Blessing|[consumed]')
    assert t.mon('p1a: Miraidon').moves['revivalblessing']['pp']==1


def test_fainted_terapagos_maximum_hp_is_unknown_until_revealed():
    t=Tracker('p1');t.feed('|switch|p1a: Terapagos|Terapagos-Terastal, L77|265/265\n|-terastallize|p1a: Terapagos|Stellar\n|-formechange|p1a: Terapagos|Terapagos-Stellar\n|-heal|p1a: Terapagos|373/373\n|faint|p1a: Terapagos')
    assert t.mon('p1a: Terapagos').maxhp is None
    t.line('|-heal|p1a: Terapagos|132/265|[from] move: Revival Blessing')
    assert t.mon('p1a: Terapagos').maxhp==265


@pytest.mark.parametrize('event,expected',[
 ('|-setboost|p2a: Pikachu|atk|3',{'atk':3,'def':-1}),
 ('|-clearboost|p2a: Pikachu',{'atk':0,'def':0}),
 ('|-clearnegativeboost|p2a: Pikachu',{'atk':2,'def':0}),
 ('|-clearpositiveboost|p2a: Pikachu',{'atk':0,'def':-1}),
 ('|-invertboost|p2a: Pikachu',{'atk':-2,'def':1}),
])
def test_boost_control_protocol(event,expected):
    t=tracker();t.mon('p2a: Pikachu').boosts={'atk':2,'def':-1};t.line(event)
    assert t.mon('p2a: Pikachu').boosts==expected


def test_field_and_side_condition_end_and_court_change():
    t=tracker();t.feed('|turn|4\n|-sidestart|p1: ours|Reflect\n|-fieldstart|move: Electric Terrain\n|-fieldstart|move: Trick Room\n|-swapsideconditions')
    assert t.sides['p2'].conditions=={'reflect':1}
    assert t.sides['p2'].condition_since=={'reflect':4}
    t.feed('|-sideend|p2: foe|Reflect\n|-fieldend|move: Electric Terrain\n|-fieldend|move: Trick Room\n|-weather|RainDance\n|-weather|none')
    assert not t.sides['p2'].conditions and not t.terrain and not t.field and not t.weather


def test_status_cures_volatile_end_and_result():
    t=tracker();t.feed('|-status|p2a: Pikachu|brn\n|-curestatus|p2a: Pikachu|brn\n|-start|p2a: Pikachu|Substitute\n|-end|p2a: Pikachu|Substitute\n|win|ours')
    assert not t.mon('p2a: Pikachu').status and not t.mon('p2a: Pikachu').volatiles
    assert t.winner=='ours'


def test_copy_and_swap_boosts():
    t=tracker();t.mon('p1a: Miraidon').boosts={'atk':2};t.mon('p2a: Pikachu').boosts={'spa':3}
    t.line('|-swapboost|p1a: Miraidon|p2a: Pikachu|atk, spa')
    assert t.mon('p1a: Miraidon').boosts=={'atk':0,'spa':3}
    t.line('|-copyboost|p2a: Pikachu|p1a: Miraidon')
    assert t.mon('p2a: Pikachu').boosts=={'atk':0,'spa':3}
