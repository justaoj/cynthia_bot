import copy
from poke_engine import Pokemon, Move, Side, State, generate_instructions, monte_carlo_tree_search
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot, restore
from cynthia.engine.context_v4 import ContextTracker, ContextFloor, correct_context, convert_context
from cynthia.engine.mechanics import build_world
from cynthia.eval.simulator import Simulator


def play_one(ours, theirs, one='move 1', two='move 1'):
    with Simulator() as sim:
        state = sim.call(op='init', seed=[44, 21, 7, 6], p1={'team': [ours]}, p2={'team': [theirs]})
        state = sim.call(op='choose', side='p1', choice=one)
        state = sim.call(op='choose', side='p2', choice=two)
        return state, sim.call(op='frame')


def tracked(view):
    tracker = ContextTracker('p1'); tracker.feed(view['log']); tracker.update_request(view['request'])
    return tracker


def test_actual_failed_rest_then_spore_is_normal_sleep():
    state, truth = play_one({'species':'Eevee','ability':'Run Away','moves':['rest']}, {'species':'Amoonguss','ability':'Effect Spore','moves':['spore']})
    tracker = tracked(state['views'][0])
    assert '|-fail|' in state['views'][0]['log']
    assert not tracker.public_mechanics['pokemon']['p1:Eevee']['rest']
    assert truth['sides'][0]['pokemon'][0]['status']=='slp'


def test_actual_white_herb_unburden_reaches_native_and_resets_on_switch():
    state, truth = play_one({'species':'Hawlucha','ability':'Unburden','item':'White Herb','moves':['closecombat']}, {'species':'Slowbro','ability':'Oblivious','moves':['slackoff']})
    tracker = tracked(state['views'][0]); request=state['views'][0]['request']
    assert 'unburden' in truth['sides'][0]['pokemon'][0]['volatiles']
    world=correct_context(build_world(tracker,request,12),tracker)
    native=convert_context(world.frame)
    assert 'unburden' in native.side_one.volatile_statuses
    tracker.feed('|switch|p1a: Eevee|Eevee|100/100\n|switch|p1a: Hawlucha|Hawlucha|100/100')
    assert not tracker.public_mechanics['native_context']['p1:Hawlucha'].get('item_lost_this_entry')


def test_native_unburden_changes_action_order():
    def state(flags):
        return State(side_one=Side(pokemon=[Pokemon(id='hawlucha',hp=1,maxhp=100,ability='unburden',speed=100,moves=[Move(id='tackle')])],volatile_statuses=flags),side_two=Side(pokemon=[Pokemon(id='eevee',hp=1,maxhp=100,speed=150,moves=[Move(id='tackle')])]))
    for flags, loser in [(set(), 'side_one'), ({'unburden'}, 'side_two')]:
        before=state(flags)
        for branch in generate_instructions(before,'tackle','tackle'):
            assert getattr(before.apply_instructions(branch),loser).pokemon[0].hp==0


def test_actual_truant_alternates_without_resetting_at_every_decision():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[44,21,7,6],p1={'team':[{'species':'Slaking','ability':'Truant','moves':['tackle']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']}]})
        tracker=ContextTracker('p1'); offset=0
        for expected in [True,False,True]:
            state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
            view=state['views'][0];tracker.feed(view['log'][offset:]);offset=len(view['log']);tracker.update_request(view['request'])
            truth=sim.call(op='frame');world=correct_context(build_world(tracker,view['request'],15),tracker)
            assert ('truant' in truth['sides'][0]['pokemon'][0]['volatiles'])==expected
            assert ('truant' in convert_context(world.frame).side_one.volatile_statuses)==expected


def test_actual_recharge_reaches_native_and_legal_client_choice():
    state, truth=play_one({'species':'Porygon-Z','ability':'Adaptability','moves':['hyperbeam']},{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']})
    view=state['views'][0];tracker=tracked(view);world=correct_context(build_world(tracker,view['request'],14),tracker)
    assert 'mustrecharge' in truth['sides'][0]['pokemon'][0]['volatiles']
    native=convert_context(world.frame)
    assert 'mustrecharge' in native.side_one.volatile_statuses
    assert [m.move_choice for m in monte_carlo_tree_search(native,iterations=50,threads=1).side_one]==['No Move']
    assert ContextFloor(10,1).choose(tracker,view['request']) in legal_actions(view['request'])
    tracker.feed('|cant|p1a: Porygon-Z|recharge')
    assert not tracker.public_mechanics['native_context']['p1:Porygon-Z']['mustrecharge']


def test_lifecycle_memory_roundtrips_and_core_tracker_is_unchanged():
    text='|switch|p1a: Hawlucha|Hawlucha|100/100\n|-enditem|p1a: Hawlucha|White Herb\n|turn|2'
    tracker=ContextTracker('p1');tracker.feed(text);core=Tracker('p1');core.feed(text)
    snapshot=tracker.snapshot();snapshot.pop('public_mechanics');assert snapshot==core.snapshot()
    assert restore(policy_snapshot(tracker)).public_mechanics==tracker.public_mechanics


def test_suppression_prevents_unburden_and_clears_old_activation():
    tracker=ContextTracker('p1');tracker.feed('|switch|p1a: Hawlucha|Hawlucha|100/100\n|-ability|p1a: Hawlucha|Unburden\n|-enditem|p1a: Hawlucha|White Herb\n|-start|p1a: Hawlucha|Gastro Acid')
    assert not tracker.public_mechanics['native_context']['p1:Hawlucha'].get('item_lost_this_entry')
    tracker.feed('|-enditem|p1a: Hawlucha|Sitrus Berry')
    assert not tracker.public_mechanics['native_context']['p1:Hawlucha'].get('item_lost_this_entry')
