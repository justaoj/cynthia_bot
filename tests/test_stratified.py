import copy
from cynthia.engine.stratified import systematic_indices,StratifiedFloor
from cynthia.engine.mechanics import MechanicsTracker
from cynthia.engine.worlds import canonical
from cynthia.eval.simulator import Simulator


def test_systematic_sampling_represents_posterior_mass_without_empty_strata():
    assert systematic_indices([.25,.5,.25],4,.1)==[0,1,1,2]
    assert systematic_indices([0,1,0],4,.5)==[1,1,1,1]


def test_worlds_keep_nuisance_bench_fixed_while_sampling_active_posterior():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[23,0,7,6],p1={'seed':[23,0,2026,1]},p2={'seed':[23,0,2026,2]});view=state['views'][0]
        tracker=MechanicsTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
        policy=StratifiedFloor(100,4,seed=5);policy._common_team=None
        worlds=[policy.build_world(tracker,view['request'],seed) for seed in [10,11,12,13]]
        key=canonical(tracker.sides['p2'].pokemon[tracker.sides['p2'].active].species)
        benches=[[c for c in world.sampled_sets if canonical(c['species'])!=key] for world in worlds]
        assert all(bench==benches[0] for bench in benches[1:])
        assert all(len(world.sampled_sets)==6 for world in worlds)
