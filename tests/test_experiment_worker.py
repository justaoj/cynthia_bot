import pytest
from cynthia.engine.remote_experiment import ExperimentPolicy
from cynthia.engine.identity_history_v7 import IdentityTracker
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


@pytest.mark.parametrize('kind',['identity','expectedvalue','identityvalue'])
def test_isolated_experiment_uses_selected_native_and_retained_public_history(kind):
    with Simulator() as sim:
        state=sim.call(op='init',seed=[93,22,33,44],p1={'team':[{'species':'Pawmot','ability':'Iron Fist','moves':['revivalblessing','closecombat']},{'species':'Eevee','ability':'Run Away','moves':['splash']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']}]})
        for choice in ['move 1','switch 2','switch 2']:
            state=sim.call(op='choose',side='p1',choice=choice);state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][1];tracker=IdentityTracker('p2');tracker.feed(view['log']);tracker.update_request(view['request'])
        policy=ExperimentPolicy('runs/engine/versions/struggle_pr29',50,1,seed=0,kind=kind)
        try:
            policy.observe_public(view['log']);action=policy.choose(tracker,view['request'])
            assert action in legal_actions(view['request'])
            assert policy.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
            assert policy.last_diagnostics['native_identity']['policy_kind']==kind
            if kind in {'identity','identityvalue'}:assert policy.last_diagnostics['identity_inferences']>=1
            if kind in {'expectedvalue','identityvalue'}:assert 'expected_values' in policy.last_diagnostics
        finally:policy.close()
