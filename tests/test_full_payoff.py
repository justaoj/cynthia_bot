from types import SimpleNamespace
import random
import pytest
from cynthia.engine.full_payoff import response_scores,sampled_child,continuation

def test_complete_response_changes_action_with_opponent_prediction():
 uniform=response_scores([1.,0.,.4,.4],['a','b'],['x','y'],{'y':1.},0)
 learned=response_scores([1.,0.,.4,.4],['a','b'],['x','y'],{'y':1.},.5)
 assert max(uniform,key=uniform.get)=='a' and max(learned,key=learned.get)=='b'
 with pytest.raises(ValueError):response_scores([1.],['a'],['x','y'],{},0)
 with pytest.raises(ValueError):response_scores([float('nan')],['a'],['x'],{},0)

def test_native_transition_is_probability_weighted_and_switch_prefix_removed(monkeypatch):
 import cynthia.engine.full_payoff as m
 branches=[SimpleNamespace(percentage=0,value='impossible'),SimpleNamespace(percentage=100,value='child')];seen=[]
 def generate(state,a,b):seen.append((a,b));return branches
 monkeypatch.setattr(m,'generate_instructions',generate)
 state=SimpleNamespace(apply_instructions=lambda b:b.value)
 assert sampled_child(state,'switch pikachu','nomove',random.Random(1))=='child'
 assert seen==[('pikachu','none')]

def test_terminal_cell_needs_no_search_and_nonterminal_uses_native_visit_value(monkeypatch):
 import cynthia.engine.full_payoff as m
 state=SimpleNamespace(side_one=SimpleNamespace(pokemon=[SimpleNamespace(hp=10)]),side_two=SimpleNamespace(pokemon=[SimpleNamespace(hp=0)]))
 assert continuation(state,0)==(1.,0,0)
 state.side_two.pokemon[0].hp=10
 monkeypatch.setattr(m,'monte_carlo_tree_search',lambda *a,**kw:SimpleNamespace(side_one=[SimpleNamespace(visits=3,total_score=2.),SimpleNamespace(visits=1,total_score=.5)],total_visits=4))
 assert continuation(state,5)==(.625,5,4)
