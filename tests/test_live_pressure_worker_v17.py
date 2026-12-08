import pytest
from cynthia.engine.remote_live_pressure_v17 import LivePressureNativePolicy
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.eval.simulator import Simulator
from cynthia.battle.actions import legal_actions


@pytest.mark.parametrize('kind',['livepressure','conditionalorigin'])
def test_conditional_worker_uses_actual_fork_and_accepts_public_item_history(kind):
    with Simulator() as sim:
        state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','moves':['softboiled'],'ability':'Natural Cure'},{'species':'Iron Bundle','level':78,'moves':['hydropump'],'ability':'Quark Drive','item':'Choice Specs'}]},p2={'team':[{'species':'Mew','moves':['knockoff','splash'],'ability':'Synchronize'}]})
        for own,foe in [('switch 2','move 1'),('switch 2','move 2'),('switch 2','move 2')]:
            state=sim.call(op='choose',side='p1',choice=own);state=sim.call(op='choose',side='p2',choice=foe)
        view=state['views'][1];tracker=LivePressureMovesTracker('p2');tracker.feed(view['log']);tracker.update_request(view['request'])
        assert tracker.conditional_items()['Iron Bundle']['item']==''
        policy=LivePressureNativePolicy('runs/engine/versions/struggle_pr29',20,1,False,'argmax',0,kind)
        try:
            policy.observe_public(view['log']);assert policy.choose(tracker,view['request']) in legal_actions(view['request'])
            assert policy.native_identity['policy_kind']==kind and policy.native_identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
            assert not policy.last_diagnostics['world_errors']
        finally:policy.close()
