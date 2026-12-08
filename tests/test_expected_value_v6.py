from types import SimpleNamespace
from cynthia.battle.actions import Action,legal_actions
from cynthia.engine.expected_value_v6 import root_values,ExpectedValueBayesFloor
from cynthia.engine.choice_context_v5 import ChoiceTracker
from cynthia.eval.simulator import Simulator


def results(a_visits,a_score,b_visits,b_score):
    return SimpleNamespace(side_one=[SimpleNamespace(move_choice='tackle',visits=a_visits,total_score=a_score),SimpleNamespace(move_choice='splash',visits=b_visits,total_score=b_score)])


def test_expected_value_across_worlds_can_avoid_a_majority_vote_catastrophe():
    actions=[Action('move 1','tackle'),Action('move 2','splash')];world=SimpleNamespace(own_switches={})
    worlds=[results(900,459,100,50),results(900,459,100,50),results(10,0,990,990)]
    visits={a.command:sum(w.side_one[i].visits/1000 for w in worlds)/3 for i,a in enumerate(actions)}
    values={a.command:sum(root_values(w,world,actions)[a.command] for w in worlds)/3 for a in actions}
    assert max(visits,key=visits.get)=='move 1'
    assert max(values,key=values.get)=='move 2'


def test_unvisited_option_is_neutral_but_unavailable_option_is_not_invented():
    actions=[Action('move 1','tackle'),Action('move 2','splash')];world=SimpleNamespace(own_switches={})
    result=SimpleNamespace(side_one=[SimpleNamespace(move_choice='tackle',visits=0,total_score=0)])
    assert root_values(result,world,actions)=={'move 1':.5,'move 2':0.}


def test_real_native_value_path_returns_a_legal_action():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[777,0,7,6],p1={'seed':[777,0,2026,1]},p2={'seed':[777,0,2026,2]});view=state['views'][0]
        tracker=ChoiceTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
        policy=ExpectedValueBayesFloor(20,2,seed=0);policy.observe_public(view['log']);action=policy.choose(tracker,view['request'])
        assert action in legal_actions(view['request'])
        assert 'expected_values' in policy.last_diagnostics or policy.last_diagnostics.get('fallback_reason')
