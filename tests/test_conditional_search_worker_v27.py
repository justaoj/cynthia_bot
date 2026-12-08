import pytest
from cynthia.engine.remote_conditional_search_v27 import ConditionalSearchNativePolicy
from cynthia.engine.private_pp_v24 import PrivatePPTracker
from cynthia.client.conditional_search_main_v27 import Client
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


def test_source_pinned_mechanics_worker_restores_clock_cache_and_chooses_legally():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[101,27,33,44],p1={'seed':[43,2026,12,7]},p2={'seed':[44,2026,12,7]});view=state['views'][0];t=PrivatePPTracker('p1');t.feed(view['log']);t.update_request(view['request']);p=ConditionalSearchNativePolicy('runs/engine/versions/struggle_pr29',40,1,False,'argmax',0,'conditionalsearch')
  try:
   p.observe_public(view['log']);assert p.choose(t,view['request']) in legal_actions(view['request']);assert p.native_identity['policy_kind']=='conditionalsearch' and p.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c';assert not p.last_diagnostics['world_errors'];assert p.last_diagnostics['configured_aggregate_budget_ms']==40
  finally:p.close()


def test_new_client_keeps_protected_account_and_room_policy_guards():
 with pytest.raises(ValueError,match='prohibited'):Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='conditionalsearch')
 c=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='conditionalsearch',processes=0,search_ms=10,worlds=1)
 assert c.policy_name=='conditionalsearch' and c.policy.__class__.__name__=='ConditionalSearchFloor'
