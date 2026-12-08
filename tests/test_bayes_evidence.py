from cynthia.engine.bayes_evidence import BayesFloor
from cynthia.engine.mechanics import MechanicsTracker
from cynthia.engine.remote_native import RemoteNativePolicy
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


def test_combined_policy_retains_both_independent_evidence_memories():
    policy=BayesFloor(10,1)
    policy.speed_memory.history={'pikachu':[{'fixture':True}]};policy.item_memory.history={'greattusk':[{'item':'boosterenergy'}]}
    policy.reset_episode()
    assert not policy.speed_memory.history and not policy.item_memory.history


def test_generic_isolated_worker_delivers_public_delta_to_combined_policy():
    policy=RemoteNativePolicy('current',10,1,seed=8,kind='bayes',worker_script='scripts/native_variant_worker.py')
    try:
        with Simulator() as sim:
            state=sim.call(op='init',seed=[321,0,7,6],p1={'seed':[321,0,2026,1]},p2={'seed':[321,0,2026,2]});view=state['views'][0]
            tracker=MechanicsTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request']);policy.observe_public(view['log'])
            result=policy.choose(tracker,view['request'])
            assert result in legal_actions(view['request'])
            assert policy.last_diagnostics['native_identity']['policy_kind']=='bayes'
    finally:policy.close()
