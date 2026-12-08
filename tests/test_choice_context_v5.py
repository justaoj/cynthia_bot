import copy
from poke_engine import monte_carlo_tree_search
from cynthia.engine.choice_context_v5 import ChoiceTracker,correct_choice
from cynthia.engine.context_v4 import convert_context,correct_context
from cynthia.engine.mechanics import build_world
from cynthia.eval.simulator import Simulator


def fixture():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[61,22,33,44],p1={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']}]},p2={'team':[{'species':'Kyurem','ability':'Pressure','item':'Choice Specs','moves':['icebeam','earthpower']}]})
        state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][0];tracker=ChoiceTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
        candidate={'species':'kyurem','level':100,'moves':['icebeam','earthpower'],'item':'choicespecs','ability':'pressure','tera_type':'Dragon'}
        world=correct_context(build_world(tracker,view['request'],12,[candidate]),tracker)
        actual={m['id'] for m in state['views'][1]['request']['active'][0]['moves'] if not m.get('disabled') and m.get('pp',0)>0}
        return tracker,world,actual


def native_moves(world):
    state=convert_context(world.frame);result=monte_carlo_tree_search(state,iterations=50,threads=1)
    return {m.move_choice.removesuffix('-tera') for m in result.side_two if not m.move_choice.startswith('switch ')}


def test_native_last_move_alone_does_not_enforce_actual_choice_lock():
    tracker,world,actual=fixture()
    assert actual=={'icebeam'}
    assert native_moves(world)=={'icebeam','earthpower'}
    assert native_moves(correct_choice(world,tracker))==actual


def test_item_receipt_after_last_move_never_inherits_old_lock():
    tracker,world,actual=fixture();tracker.feed('|-item|p2a: Kyurem|Choice Specs|[from] move: Trick')
    result=correct_choice(world,tracker)
    assert not result.frame['sides'][1]['pokemon'][0].get('choice_lock_projected')
    assert native_moves(result)=={'icebeam','earthpower'}


def test_ambiguous_multi_move_entry_does_not_invent_a_choice_lock():
    tracker,world,actual=fixture();tracker.feed('|move|p2a: Kyurem|Earth Power|p1a: Blissey')
    assert not correct_choice(world,tracker).frame['sides'][1]['pokemon'][0].get('choice_lock_projected')


def test_suppressed_item_and_klutz_hypotheses_are_left_unsupported():
    tracker,world,actual=fixture();tracker.feed('|-fieldstart|move: Magic Room')
    assert not correct_choice(world,tracker).frame['sides'][1]['pokemon'][0].get('choice_lock_projected')
    tracker,world,actual=fixture();world.frame['sides'][1]['pokemon'][0]['ability']='klutz'
    assert not correct_choice(world,tracker).frame['sides'][1]['pokemon'][0].get('choice_lock_projected')
