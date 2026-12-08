import json,subprocess
from pathlib import Path
from types import SimpleNamespace
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.learn.floor_components import ActionLikelihoodFloor,LearningFloor

def fixture():
 r=json.loads(subprocess.check_output(['node','scripts/snow_fixture_v130.cjs'],text=True));t=AbilityMovesTracker('p1');t.feed(r['log']);t.update_request(r['request']);return r,t

def test_action_component_preserves_current_floor_inputs_and_conditioned_snow(monkeypatch):
 import cynthia.learn.action_beliefs as module
 monkeypatch.setattr(module,'NeuralPolicy',lambda *args:SimpleNamespace())
 r,t=fixture();baseline=SnowAbilityDamageFloor(seed=42,budget_ms=500,worlds=4);candidate=ActionLikelihoodFloor('unused',seed=42,budget_ms=500,worlds=4)
 one=baseline.build_world(t,r['request'],42);two=candidate.propose_world(t,r['request'],42)
 assert baseline.convert_world(one).to_string()==candidate.convert_world(two).to_string()
 conditioned=candidate.propose_world(t,r['request'],42,opponent_team=two.sampled_sets)
 assert candidate.convert_world(conditioned).weather=='snow' and t.weather=='snowscape'
 assert isinstance(candidate.damage_memory,type(baseline.damage_memory))

def test_learning_component_uses_corrected_builder_and_conversion(monkeypatch):
 import cynthia.search.uct as module
 monkeypatch.setattr(module,'BatchedEvaluator',lambda *args:SimpleNamespace(policy=SimpleNamespace(feature_compatibility=[])))
 r,t=fixture();candidate=LearningFloor('unused',seed=42,budget_ms=500,worlds=4);baseline=SnowAbilityDamageFloor(seed=42,budget_ms=500,worlds=4)
 one=candidate.build_world(t,r['request'],42);two=baseline.build_world(t,r['request'],42)
 assert candidate.convert_world(one).to_string()==baseline.convert_world(two).to_string()

def test_action_component_clears_episode_specific_history(monkeypatch):
 import cynthia.learn.action_beliefs as module
 monkeypatch.setattr(module,'NeuralPolicy',lambda *args:SimpleNamespace())
 policy=ActionLikelihoodFloor('unused');policy.history=[{'old':True}];policy.prepared=[object()];policy.reset_episode()
 assert not policy.history and not policy.prepared and policy.public is None and policy.pending is None


def test_action_history_accepts_actual_worker_restored_snapshot(monkeypatch):
 import cynthia.learn.action_beliefs as module
 from cynthia.client.worker import policy_snapshot,restore
 from cynthia.battle.tracker import Tracker
 monkeypatch.setattr(module,'NeuralPolicy',lambda *args:SimpleNamespace())
 monkeypatch.setattr(SnowAbilityDamageFloor,'choose',lambda *args:SimpleNamespace(command='move 1'))
 r,t=fixture();policy=ActionLikelihoodFloor('unused');policy.public=Tracker('p1');policy.public.feed(r['log'])
 restored=restore(policy_snapshot(t));policy.choose(restored,r['request'])
 assert policy.pending['tracker'].weather=='snowscape'
 restored.weather='';assert policy.pending['tracker'].weather=='snowscape'
 assert policy.pending['request']==r['request']
