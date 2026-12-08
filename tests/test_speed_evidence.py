from cynthia.engine.speed_evidence import SpeedMemory,constraint_likelihood
from cynthia.engine.mechanics import MechanicsTracker


def test_speed_evidence_downweights_incompatible_scarf_and_reverses_trickroom():
    candidate={'species':'Eevee','level':100,'speed':250,'item':'choicescarf','ability':'static'}
    obs={'own_speed':200,'foe_item':None,'foe_ability':None,'own_first':True,'trickroom':False}
    assert constraint_likelihood(candidate,[obs])==.02
    assert constraint_likelihood({**candidate,'item':'lifeorb'},[obs])==1
    assert constraint_likelihood(candidate,[{**obs,'trickroom':True}])==1


def setup():
    tracker=MechanicsTracker('p1');tracker.feed('|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Pikachu|Pikachu|100/100\n|-ability|p2a: Pikachu|Static\n|turn|1')
    own=tracker.sides['p1'].pokemon['Eevee'];own.stats={'spe':200};own.ability='runaway';own.item=''
    request={'active':[{'moves':[{'id':'tackle','pp':10}]}]}
    return tracker,request


def test_records_only_comparable_attacking_moves_from_confirmed_identity():
    tracker,request=setup();memory=SpeedMemory();memory.start(tracker,request)
    memory.feed('|move|p1a: Eevee|Tackle|p2a: Pikachu\n|move|p2a: Pikachu|Thunderbolt|p1a: Eevee\n|turn|2')
    assert memory.history['pikachu'][0]['own_first']
    memory.start(tracker,request);memory.feed('|move|p1a: Eevee|Quick Attack|p2a: Pikachu\n|move|p2a: Pikachu|Thunderbolt|p1a: Eevee\n|turn|2')
    assert len(memory.history['pikachu'])==1


def test_switch_item_change_or_uncertain_identity_invalidates_inference():
    for change in ['|switch|p2a: Raichu|Raichu|100/100','|-enditem|p2a: Pikachu|Choice Scarf']:
        tracker,request=setup();memory=SpeedMemory();memory.start(tracker,request)
        memory.feed('|move|p1a: Eevee|Tackle|p2a: Pikachu\n'+change+'\n|move|p2a: Pikachu|Thunderbolt|p1a: Eevee\n|turn|2')
        assert not memory.history
    tracker.appearance_confirmed['p2']=False;memory.start(tracker,request);assert memory.pending is None


def test_cached_prior_speed_already_includes_scarf_and_is_not_scaled_twice():
    from cynthia.engine.worlds import priors
    candidate=next(c for c in priors().data['species']['komala']['sets'] if c['item']=='choicescarf')
    obs={'own_speed':311,'foe_item':None,'foe_ability':'comatose','own_first':True,'trickroom':False}
    assert candidate['speed']==244
    assert constraint_likelihood(candidate,[obs])==1
    assert constraint_likelihood(candidate,[{**obs,'foe_item':''}])==1
