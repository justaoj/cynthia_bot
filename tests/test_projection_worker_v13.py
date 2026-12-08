import pytest
from cynthia.engine.remote_projection_v13 import ProjectionPolicy
from cynthia.engine.tera_return_v11 import TeraReturnTracker
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


@pytest.mark.parametrize('kind',['terareturn','choicebayes'])
def test_projection_worker_selects_actual_native_and_receives_public_tera_state(kind):
    with Simulator() as sim:
        state=sim.call(op='init',seed=[99,22,33,44],p1={'team':[{'species':'Regirock','level':83,'ability':'Clear Body','teraType':'Fighting','moves':['rest']},{'species':'Chien-Pao','level':72,'ability':'Sword of Ruin','moves':['sacredsword']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['splash']}]})
        for choice in ['move 1 terastallize','switch 2','switch 2','switch 2']:
            state=sim.call(op='choose',side='p1',choice=choice);state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][1];tracker=TeraReturnTracker('p2');tracker.feed(view['log']);tracker.update_request(view['request'])
        policy=ProjectionPolicy('runs/engine/versions/struggle_pr29',20,1,False,'argmax',0,kind)
        try:
            policy.observe_public(view['log']);action=policy.choose(tracker,view['request'])
            assert action in legal_actions(view['request'])
            assert policy.native_identity['policy_kind']==kind
            assert policy.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
            assert not policy.last_diagnostics['world_errors']
        finally:policy.close()
