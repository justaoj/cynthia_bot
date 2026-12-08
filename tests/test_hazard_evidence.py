from cynthia.engine.hazard_evidence import HazardMemory,hazard_likelihood
from cynthia.engine.mechanics import MechanicsTracker


def fixture(extra=''):
    text='|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Moltres|Moltres|100/100\n'+extra+'|-damage|p2a: Moltres|50/100|[from] Stealth Rock\n|-ability|p2a: Moltres|Pressure\n|turn|2'
    tracker=MechanicsTracker('p1');tracker.feed(text);memory=HazardMemory();memory.feed(text);memory.start(tracker,{})
    return memory


def test_confirmed_hazard_damage_penalizes_boots_without_hard_elimination():
    memory=fixture();assert memory.history['moltres']
    assert hazard_likelihood({'item':'heavydutyboots','ability':'pressure'},memory.history['moltres'])==.05
    assert hazard_likelihood({'item':'choicescarf','ability':'pressure'},memory.history['moltres'])==1


def test_item_loss_before_hazard_never_rejects_original_boots():
    assert not fixture('|-enditem|p1a: Eevee|Eviolite\n').history
    assert not fixture('|move|p1a: Eevee|Trick|p2a: Moltres\n').history


def test_suppressed_items_and_unconfirmed_identities_are_excluded():
    assert not fixture('|-fieldstart|move: Magic Room\n').history
    assert hazard_likelihood({'item':'heavydutyboots','ability':'klutz'},[{}])==1
    tracker=MechanicsTracker('p1');text='|switch|p2a: Moltres|Moltres|100/100\n|-damage|p2a: Moltres|50/100|[from] Stealth Rock'
    tracker.feed(text);memory=HazardMemory();memory.feed(text);memory.start(tracker,{})
    assert not memory.history


def test_later_item_change_cannot_invalidate_original_fact_or_repeat_penalty():
    memory=fixture();memory.feed('|-enditem|p2a: Moltres|Choice Scarf');assert memory.history['moltres']
    assert hazard_likelihood({'item':'heavydutyboots'},memory.history['moltres']*5)==.05


def test_actual_showdown_hazards_distinguish_effective_boots():
    from cynthia.eval.simulator import Simulator
    for item, expected in [('Choice Specs',True),('Heavy-Duty Boots',False)]:
        with Simulator() as sim:
            state=sim.call(op='init',seed=[11,22,33,44],p1={'team':[{'species':'Clefable','ability':'Magic Guard','moves':['stealthrock','splash']}]},p2={'team':[{'species':'Eevee','ability':'Run Away','moves':['splash']},{'species':'Kyurem','ability':'Pressure','item':item,'moves':['icebeam']}]})
            state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
            state=sim.call(op='choose',side='p1',choice='move 2');state=sim.call(op='choose',side='p2',choice='switch 2')
            view=state['views'][0];tracker=MechanicsTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
            memory=HazardMemory();memory.feed(view['log']);memory.start(tracker,view['request'])
            assert bool(memory.history.get('kyurem'))==expected
