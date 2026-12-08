import copy
from cynthia.engine.bench_recovery_v9 import RecoveryTracker,correct_bench_recovery
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.worlds import World
from cynthia.client.worker import restore,policy_snapshot
from cynthia.battle.tracker import Tracker
from cynthia.eval.simulator import Simulator


def frame(tracker,ability='regenerator'):
    return World({'sides':[{}, {'active_index':1,'pokemon':[{'name':'Amoonguss','ability':ability,'hp':100,'maxhp':300},{'name':'Eevee','ability':'runaway','hp':100,'maxhp':100}]}]},0,{})


def test_actual_switch_out_recovers_only_a_sampled_bench_and_core_stays_public():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[99,11,22,33],p1={'team':[{'species':'Amoonguss','ability':'Regenerator','moves':['clearsmog']},{'species':'Eevee','ability':'Run Away','moves':['splash']}]},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['seismictoss','splash']}]})
        state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
        state=sim.call(op='choose',side='p1',choice='switch 2');state=sim.call(op='choose',side='p2',choice='move 2',truth=True)
        log=state['views'][1]['log'];tracker=RecoveryTracker('p2');tracker.feed(log);tracker.update_request(state['views'][1]['request'])
        plain=Tracker('p2');plain.feed(log);plain.update_request(state['views'][1]['request'])
        core=tracker.snapshot();core.pop('public_mechanics');assert core==plain.snapshot()
        assert tracker.public_mechanics['bench_recovery']['p1:Amoonguss']['hp']<100
        truth=next(p for p in state['fullState']['sides'][0]['pokemon'] if p['set']['species']=='Amoonguss')
        world=frame(tracker);world.frame['sides'][1]['pokemon'][0]['maxhp']=truth['maxhp']
        world=correct_bench_recovery(world,tracker);mon=world.frame['sides'][1]['pokemon'][0]
        assert mon['hp_interval'][0]<=truth['hp']<=mon['hp_interval'][1]
        assert mon['hp']>inference_view(tracker).sides['p1'].pokemon['Amoonguss'].hp*truth['maxhp']//100
        restored=restore(policy_snapshot(tracker));assert correct_bench_recovery(frame(tracker),restored).frame==correct_bench_recovery(frame(tracker),tracker).frame
        unchanged=frame(tracker,'effectspore');before=copy.deepcopy(unchanged.frame);correct_bench_recovery(unchanged,tracker);assert unchanged.frame==before
        state=sim.call(op='choose',side='p1',choice='switch 2');state=sim.call(op='choose',side='p2',choice='move 2')
        tracker.feed(state['views'][1]['log'][len(log):]);assert 'p1:Amoonguss' not in tracker.public_mechanics['bench_recovery']


def test_unsupported_identity_suppression_and_ability_changes_do_not_infer_healing():
    for suffix in ['', '\n|-start|p1a: Amoonguss|Gastro Acid', '\n|-ability|p1a: Amoonguss|Truant|[from] move: Skill Swap']:
        tracker=RecoveryTracker('p2')
        tracker.feed('|switch|p1a: Amoonguss|Amoonguss|60/100'+suffix+'\n|switch|p1a: Eevee|Eevee|100/100')
        assert not tracker.public_mechanics['bench_recovery']
    tracker=RecoveryTracker('p2');tracker.feed('|switch|p1a: Amoonguss|Amoonguss|60/100\n|move|p1a: Amoonguss|Clear Smog|p2a: Weezing\n|switch|p2a: Weezing|Weezing|100/100\n|-ability|p2a: Weezing|Neutralizing Gas\n|switch|p1a: Eevee|Eevee|100/100')
    assert not tracker.public_mechanics['bench_recovery']


def test_confirmed_outgoing_suppression_and_illusion_fallback_block_projection():
    for effect in ['|-start|p1a: Amoonguss|Gastro Acid','|-endability|p1a: Amoonguss|Regenerator']:
        tracker=RecoveryTracker('p2')
        tracker.feed('|switch|p1a: Amoonguss|Amoonguss|60/100\n|move|p1a: Amoonguss|Clear Smog|p2a: Eevee\n'+effect+'\n|switch|p1a: Eevee|Eevee|100/100')
        assert not tracker.public_mechanics['bench_recovery']
    tracker=RecoveryTracker('p2');tracker.feed('|switch|p1a: Amoonguss|Amoonguss|60/100\n|move|p1a: Amoonguss|Clear Smog|p2a: Eevee\n|switch|p1a: Eevee|Eevee|100/100')
    assert tracker.public_mechanics['bench_recovery']
    tracker.identity_disabled=True;world=frame(tracker);before=copy.deepcopy(world.frame);correct_bench_recovery(world,tracker);assert world.frame==before
