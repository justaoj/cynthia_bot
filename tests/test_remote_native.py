from cynthia.engine.remote_native import RemoteNativePolicy
from cynthia.engine.mechanics import MechanicsTracker
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


def test_remote_worker_keeps_public_memory_and_returns_legal_action():
    policy=RemoteNativePolicy('current',budget_ms=10,worlds=1)
    try:
        with Simulator() as sim:
            state=sim.call(op='init',seed=[321,0,7,6],p1={'seed':[321,0,2026,1]},p2={'seed':[321,0,2026,2]});view=state['views'][0]
            tracker=MechanicsTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request']);policy.observe_public(view['log'])
            action=policy.choose(tracker,view['request'])
            assert action in legal_actions(view['request'])
            assert len(policy.native_identity['binary_sha256'])==64
            assert 'native_identity' in policy.last_diagnostics
    finally:policy.close()
    assert policy.proc is None


def test_remote_control_selects_original_floor_explicitly():
    policy=RemoteNativePolicy('current-original',budget_ms=10,worlds=1)
    try:assert policy.native_identity['policy_kind']=='floor'
    finally:policy.close()
