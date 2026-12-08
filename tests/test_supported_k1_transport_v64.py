import asyncio
import pytest
from cynthia.battle.no_target_v45 import NoTargetMovesTracker
from cynthia.battle.actions import legal_actions
from cynthia.client.supported_k1_main_v64 import Client
from cynthia.engine.remote_supported_k1_v64 import SupportedNativePolicy
from cynthia.eval.simulator import Simulator


def test_protected_account_rejected_before_any_gate_or_connection():
 with pytest.raises(ValueError,match='prohibited'):
  Client('ws://127.0.0.1:8150/showdown/websocket','protected_account')


def test_real_worker_uses_pinned_binary_and_corrected_snapshot():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[103,33,44,71],p1={'seed':[103,0,2026,1]},p2={'seed':[103,0,2026,2]})
  t=NoTargetMovesTracker('p1');v=state['views'][0];t.feed(v['log']);t.update_request(v['request'])
  policy=SupportedNativePolicy('runs/engine/versions/struggle_pr29',30,1,False,'argmax',103,'supported')
  try:
   policy.observe_public(v['log'],'p1');action=policy.choose(t,v['request'])
   assert action.command in {a.command for a in legal_actions(v['request'])}
   assert policy.native_identity['policy_kind']=='supported'
   assert policy.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
   assert not policy.last_diagnostics.get('world_errors')
   assert policy.last_diagnostics['configured_aggregate_budget_ms']==30
  finally:policy.close()


def test_client_builds_corrected_tracker_and_sends_immediately_without_worker():
 # Protocol-only client path: forced single action needs no native search.
 from cynthia.eval.policies import Policy
 client=Client('ws://127.0.0.1:8150/showdown/websocket','cynthia_transport_test')
 sent=[]
 async def send(message):sent.append(message)
 client.send=send
 request={'rqid':1,'forceSwitch':[True],'side':{'id':'p1','pokemon':[{'ident':'p1: Mew','details':'Mew, L80','condition':'0 fnt','active':True,'stats':{'atk':100,'def':100,'spa':100,'spd':100,'spe':100},'moves':['psychic'],'baseAbility':'synchronize','ability':'synchronize','item':'','pokeball':'pokeball'},{'ident':'p1: Scyther','details':'Scyther, L80','condition':'100/100','active':False,'stats':{'atk':100,'def':100,'spa':100,'spd':100,'spe':100},'moves':['bugbite'],'baseAbility':'technician','ability':'technician','item':'eviolite','pokeball':'pokeball'}]}}
 import json
 # Avoid native work by supplying the random policy after tracker creation.
 asyncio.run(client.handle('>battle-gen9randombattle-transport\n|player|p1|cynthia_transport_test|\n|start\n|switch|p1a: Mew|Mew, L80|0 fnt\n|switch|p2a: Greedent|Greedent, L80|100/100'))
 room=client.rooms['battle-gen9randombattle-transport'];assert isinstance(room['tracker'],NoTargetMovesTracker);room['local_policy']=Policy('random',33)
 asyncio.run(client.handle('>battle-gen9randombattle-transport\n|request|'+json.dumps(request)))
 assert sent==['battle-gen9randombattle-transport|/choose switch 2|1']


def test_missing_supported_input_gate_blocks_client_before_any_connection(monkeypatch):
 from cynthia.eval import supported_input_gate_v63
 monkeypatch.setattr(supported_input_gate_v63,'tracker_gate_passes',lambda:False)
 with pytest.raises(RuntimeError,match='validation'):
  Client('ws://127.0.0.1:8260/showdown/websocket','cynthia_guard_test')
