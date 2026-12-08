import pytest
from cynthia.engine.remote_damage_search_v28 import DamageSearchNativePolicy
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.client.damage_search_main_v28 import Client
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


def test_source_pinned_mechanics_worker_restores_clock_cache_and_chooses_legally():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[101,27,33,44],p1={'seed':[43,2026,12,7]},p2={'seed':[44,2026,12,7]});view=state['views'][0];t=LivePressureMovesTracker('p1');t.feed(view['log']);t.update_request(view['request']);p=DamageSearchNativePolicy('runs/engine/versions/struggle_pr29',40,1,False,'argmax',0,'damagesearch')
  try:
   p.observe_public(view['log']);assert p.choose(t,view['request']) in legal_actions(view['request']);assert p.native_identity['policy_kind']=='damagesearch' and p.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c';assert not p.last_diagnostics['world_errors'];assert p.last_diagnostics['configured_aggregate_budget_ms']==40
  finally:p.close()


def test_new_client_keeps_protected_account_and_room_policy_guards():
 with pytest.raises(ValueError,match='prohibited'):Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='damagesearch')
 c=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='damagesearch',processes=0,search_ms=10,worlds=1)
 assert c.policy_name=='damagesearch' and c.policy.__class__.__name__=='DamageSearchFloor'
