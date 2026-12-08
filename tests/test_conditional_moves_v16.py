import copy
from cynthia.engine.conditional_moves_v16 import ConditionalMovesTracker,ConditionalMovesFloor,move_facts,project_move_pp
from cynthia.engine.conditional_origins_v15 import ConditionalOriginFloor
from cynthia.client.worker import restore,policy_snapshot
from cynthia.battle.tracker import Tracker
from cynthia.eval.simulator import Simulator


def test_actual_gengar_return_retains_encore_role_and_spent_pp_only_in_no_illusion_worlds():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','moves':['splash'],'ability':'Natural Cure'},{'species':'Gengar','moves':['encore','shadowball'],'ability':'Cursed Body'}]},p2={'team':[{'species':'Blissey','moves':['splash'],'ability':'Natural Cure'}]})
        for choice in ['switch 2','move 1','move 2','move 2','switch 2','switch 2']:
            state=sim.call(op='choose',side='p1',choice=choice);state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][1];t=ConditionalMovesTracker('p2');plain=Tracker('p2')
        for tracker in (t,plain):tracker.feed(view['log']);tracker.update_request(view['request'])
        core=t.snapshot();core.pop('public_mechanics');assert core==plain.snapshot()
        assert not t.identity_notes and not t.identity_disabled and not t.conditional_items_disabled
        parent=ConditionalOriginFloor(20,1,seed=0)
        for seed in range(100):
            before=parent.build_world(t,view['request'],seed)
            if move_facts(t,before.sampled_sets) and 'encore' not in next(c for c in before.sampled_sets if c['species']=='Gengar')['moves']:break
        else:raise AssertionError('No fixture exposing lost conditional role evidence')
        snapshot=policy_snapshot(t);after=ConditionalMovesFloor(20,1,seed=0).build_world(t,view['request'],seed)
        assert 'encore' in next(c for c in after.sampled_sets if c['species']=='Gengar')['moves']
        actual=next(p for p in sim.call(op='frame')['sides'][0]['pokemon'] if p['name']=='Gengar');expected={m['id']:m['pp'] for m in actual['moves']}
        projected=next(p for p in after.frame['sides'][1]['pokemon'] if p['name']=='Gengar')
        assert all(m['pp']==expected[m['id']] for m in projected['moves'] if m['id'] in expected)
        old=next(p for p in before.frame['sides'][1]['pokemon'] if p['name']=='Gengar');assert next(m for m in old['moves'] if m['id']=='shadowball')['pp']>expected['shadowball']
        restored=ConditionalMovesFloor(20,1,seed=0).build_world(restore(snapshot),view['request'],seed);assert after.frame==restored.frame and after.sampled_sets==restored.sampled_sets and policy_snapshot(t)==snapshot
        illusion=copy.deepcopy(after);illusion.sampled_sets[0]['ability']='illusion';frame=copy.deepcopy(illusion.frame);project_move_pp(illusion,t);assert illusion.frame==frame
        t.identity_disabled=True;assert not move_facts(t,after.sampled_sets)
