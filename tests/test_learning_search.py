import random
from types import SimpleNamespace
import pytest
from poke_engine import State,Side,Pokemon,Move,generate_instructions
from cynthia.search.uct import Arm,terminal,chance_branch
from cynthia.search.view import native_view,public_knowledge
from cynthia.battle.tracker import Tracker


def test_chance_transitions_are_returned_without_mutating_parent():
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='tackle')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',moves=[Move(id='tackle')])]))
    before=state.to_string();branches=generate_instructions(state,'tackle','tackle')
    assert sum(b.percentage for b in branches)==pytest.approx(100,abs=.001)
    child=state.apply_instructions(branches[chance_branch(branches,random.Random(0))])
    assert child.side_two.pokemon[0].hp<100 and state.to_string()==before
    assert terminal(state) is None
    assert terminal(State(side_one=Side(pokemon=[Pokemon(hp=0)]),side_two=Side(pokemon=[Pokemon(hp=100)])))==0


def test_hypothetical_views_hide_opponent_private_sets_and_bench():
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',item='lightball',moves=[Move(id='thunderbolt')]),Pokemon(id='raichu',moves=[Move(id='surf')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',item='eviolite',moves=[Move(id='surf')]),Pokemon(id='blastoise',item='leftovers',moves=[Move(id='earthquake')])]))
    public=Tracker('p1');public.feed('|switch|p1a: Pikachu|Pikachu|100/100\n|switch|p2a: Squirtle|Squirtle|100/100')
    known=public_knowledge(public,'p1')
    one,request=native_view(state,0,known)
    assert len(request['side']['pokemon'])==2
    assert len(one.sides['p2'].pokemon)==1
    enemy=one.sides['p2'].pokemon['squirtle']
    assert enemy.item is None and enemy.ability is None and enemy.moves=={}
    two,request=native_view(state,1,known)
    assert request['side']['pokemon'][0]['item']=='eviolite'
    assert set(two.sides['p1'].pokemon)=={'pikachu'}
    assert two.sides['p1'].pokemon['pikachu'].item is None


def test_uct_accounts_for_prior_visits_and_values():
    arm=Arm(.3);initial=arm.score(1);arm.visits=10;arm.value=0
    assert arm.score(1)<initial


def test_switch_options_from_mcts_are_translated_for_transition_api():
    from cynthia.search.uct import transition_option
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='tackle')]),Pokemon(id='raichu',moves=[Move(id='tackle')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',moves=[Move(id='tackle')])]))
    branch=generate_instructions(state,transition_option('switch raichu'),'tackle')[0]
    assert str(state.apply_instructions(branch).side_one.active_index)=='1'


def test_action_likelihood_resampling_prefers_likely_candidates():
    from cynthia.learn.action_beliefs import normalized_weights
    import math
    weights=normalized_weights([math.log(.1),math.log(.9)])
    assert weights==pytest.approx([.1,.9])
    assert sum(normalized_weights([-10000,-10001]))==pytest.approx(1)


def test_waiting_player_option_translates_to_none():
    from cynthia.search.uct import transition_option
    state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='tackle')])]),side_two=Side(pokemon=[Pokemon(id='squirtle',hp=0),Pokemon(id='wartortle',moves=[Move(id='tackle')])],force_switch=True))
    branches=generate_instructions(state,transition_option('No Move'),'wartortle')
    assert branches and str(state.apply_instructions(branches[0]).side_two.active_index)=='1'


def test_action_history_skips_unconfirmed_illusion_appearances():
    from cynthia.learn.action_beliefs import ActionWeightedFloor
    from cynthia.client.worker import policy_snapshot,restore
    policy=object.__new__(ActionWeightedFloor);policy.turn_moves=[];policy.public=Tracker('p1')
    policy.public.feed('|switch|p2a: Hydrapple|Hydrapple, L83|100/100')
    policy.history=[];policy.likelihood_cache={};policy.event_counter=0
    policy.pending={'tracker':SimpleNamespace(own='p1'),'public':restore(policy_snapshot(policy.public))}
    policy.observe_public('|move|p2a: Hydrapple|Dark Pulse|p1a: Eevee','p1')
    assert policy.history==[]
    policy.public.appearance_confirmed['p2']=True
    policy.pending={'tracker':SimpleNamespace(own='p1'),'public':restore(policy_snapshot(policy.public))}
    policy.observe_public('|move|p2a: Hydrapple|Giga Drain|p1a: Eevee','p1')
    assert len(policy.history)==1 and policy.history[0]['move']=='gigadrain'
