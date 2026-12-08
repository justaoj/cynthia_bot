import math
import pytest
from cynthia.learn.native_assistance import blend_scores,matrix_response

def test_root_blend_uses_normalized_native_shares_and_network_probabilities():
 assert blend_scores({'move 1':.6,'move 2':.4},{'move 1':.1,'move 2':.9},.2)==pytest.approx({'move 1':.5,'move 2':.5})
 assert blend_scores({'move 1':1},{'switch 2':1},.1)['switch 2']==.1

def test_response_prediction_changes_best_action_without_changing_native_payoffs():
 matrix=[1.,0.,.4,.4]
 uniform=matrix_response(matrix,2,2,[0.,1.],0)
 predicted=matrix_response(matrix,2,2,[0.,1.],.5)
 assert max(uniform['values'],key=uniform['values'].get)==0
 assert max(predicted['values'],key=predicted['values'].get)==1
 assert predicted['opponent_prediction']==[.25,.75]

def test_pruned_rows_never_acquire_fake_zero_payoffs():
 r=matrix_response([float('nan'),10.,-3.,-2.],2,2,[.5,.5],.5)
 assert r['values']=={1:-2.5} and r['pruned_rows']==1
 assert matrix_response([None,float('nan')],1,2,[.5,.5],0) is None

def test_root_network_cost_is_deducted_and_restores_configured_budget(monkeypatch):
 from types import SimpleNamespace
 import cynthia.learn.native_assistance as m
 from cynthia.engine.time_manager import TimeManager
 monkeypatch.setattr(m,'probabilities',lambda *a:({'move 1':0.,'move 2':1.},.6))
 actions=[SimpleNamespace(command='move 1'),SimpleNamespace(command='move 2')]
 monkeypatch.setattr(m,'legal_actions',lambda r:actions)
 seen=[]
 def native(self,tracker,request):
  seen.append(self.time.budget_ms);self.last_diagnostics={'shares':{'move 1':.51,'move 2':.49},'native_ms_requested':490};return actions[0]
 monkeypatch.setattr(m.SnowAbilityDamageFloor,'choose',native)
 obj=object.__new__(m.RootBlendFloor);obj.neural=object();obj.mu=.1;obj.time=TimeManager(500,False)
 assert obj.choose(None,{}).command=='move 2'
 assert seen[0]<=500 and obj.time.budget_ms==500 and obj.last_diagnostics['configured_aggregate_budget_ms']==500

def test_corpus_memory_round_trip_does_not_share_mutable_evidence():
 from types import SimpleNamespace
 from cynthia.eval.position_corpus import save_memories
 policy=SimpleNamespace(**{k:SimpleNamespace(history={'pikachu':[{'x':1}]}) for k in ('speed_memory','item_memory','damage_memory')})
 saved=save_memories(policy);policy.speed_memory.history['pikachu'][0]['x']=2
 assert saved['speed_memory']['history']['pikachu'][0]['x']==1

def test_response_clears_opponent_public_history_between_games(monkeypatch):
 from types import SimpleNamespace
 import cynthia.learn.native_assistance as m
 monkeypatch.setattr(m.SnowAbilityDamageFloor,'reset_episode',lambda self:None)
 obj=object.__new__(m.PredictedResponseFloor);obj.public=SimpleNamespace(old_game=True)
 obj.reset_episode()
 assert obj.public is None

def test_opponent_public_tracking_cost_is_charged_without_double_count(monkeypatch):
 from types import SimpleNamespace
 import cynthia.learn.native_assistance as m
 clock=iter([0.,.003]);monkeypatch.setattr(m.time,'perf_counter',lambda:next(clock))
 monkeypatch.setattr(m.SnowAbilityDamageFloor,'observe_public',lambda self,*a:setattr(self,'damage_preprocess_ms',self.damage_preprocess_ms+2.))
 monkeypatch.setattr(m,'Tracker',lambda side:SimpleNamespace(feed=lambda text:None))
 obj=object.__new__(m.PredictedResponseFloor);obj.public=None;obj.damage_preprocess_ms=0.
 obj.observe_public('|turn|2','p1')
 assert obj.damage_preprocess_ms==pytest.approx(3.)

def test_opponent_prediction_preserves_only_shared_public_context(monkeypatch):
 from types import SimpleNamespace
 import cynthia.learn.native_assistance as m
 view=SimpleNamespace(turn=0,weather='snow',terrain='',field={},sides={'sampled':'unchanged'})
 request={'sampled_private_request':True}
 monkeypatch.setattr(m,'native_view',lambda state,index,known:(view,request))
 public=SimpleNamespace(turn=37,weather='snowscape',terrain='electricterrain',field={'trickroom':{'since':35}},private_item='never copied')
 result,req=m.opponent_prediction_view(object(),[],public)
 assert result.turn==37 and result.weather=='snowscape' and result.terrain=='electricterrain'
 assert result.sides=={'sampled':'unchanged'} and req is request and not hasattr(result,'private_item')
 public.field['trickroom']['since']=1
 assert result.field['trickroom']['since']==35
