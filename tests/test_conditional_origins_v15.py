from cynthia.battle.tracker import Tracker
from cynthia.client.worker import restore,policy_snapshot
from cynthia.engine.conditional_origins_v15 import ConditionalOriginTracker,ConditionalOriginFloor,origin_facts
from cynthia.engine.conditional_items_v14 import ConditionalItemFloor
from cynthia.eval.simulator import Simulator


def test_removed_specs_conditions_original_role_after_return_and_worker_restore():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','moves':['softboiled'],'ability':'Natural Cure'},{'species':'Iron Bundle','level':78,'moves':['hydropump'],'ability':'Quark Drive','item':'Choice Specs'}]},p2={'team':[{'species':'Mew','moves':['knockoff','splash'],'ability':'Synchronize'}]})
        for own,foe in [('switch 2','move 1'),('switch 2','move 2'),('switch 2','move 2')]:
            state=sim.call(op='choose',side='p1',choice=own);state=sim.call(op='choose',side='p2',choice=foe)
        view=state['views'][1];tracker=ConditionalOriginTracker('p2');plain=Tracker('p2')
        for t in (tracker,plain):t.feed(view['log']);t.update_request(view['request'])
        snapshot=tracker.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()
        assert tracker.conditional_origins['Iron Bundle']['item']=='choicespecs'
        before_policy=ConditionalItemFloor(20,1,seed=0)
        for seed in range(100):
            before=before_policy.build_world(tracker,view['request'],seed)
            if origin_facts(tracker,before.sampled_sets) and any(c['species']=='Iron Bundle' and c['item']!='choicespecs' for c in before.sampled_sets):break
        else:raise AssertionError('Missing inconsistent original-item fixture')
        snapshot_before=policy_snapshot(tracker);policy=ConditionalOriginFloor(20,1,seed=0);after=policy.build_world(tracker,view['request'],seed)
        assert next(c for c in after.sampled_sets if c['species']=='Iron Bundle')['item']=='choicespecs'
        assert next(m for m in after.frame['sides'][1]['pokemon'] if m['name']=='Iron Bundle')['item']==''
        restored=ConditionalOriginFloor(20,1,seed=0).build_world(restore(policy_snapshot(tracker)),view['request'],seed)
        assert after.frame==restored.frame and after.sampled_sets==restored.sampled_sets
        assert policy_snapshot(tracker)==snapshot_before
        after.sampled_sets[0]['ability']='illusion';assert not origin_facts(tracker,after.sampled_sets)


def test_receipts_stop_new_origin_deductions_and_refutations_disable_existing_facts():
    t=ConditionalOriginTracker('p1');t.feed('|start\n|switch|p2a: Iron Bundle|Iron Bundle|100/100\n|-enditem|p2a: Iron Bundle|Choice Specs')
    assert t.conditional_origins['Iron Bundle']['item']=='choicespecs'
    t.feed('|-item|p2a: Iron Bundle|Choice Scarf|[from] move: Trick\n|-enditem|p2a: Iron Bundle|Choice Scarf\n|switch|p2a: Blissey|Blissey|100/100\n|-enditem|p2a: Blissey|Leftovers')
    assert list(t.conditional_origins)==['Iron Bundle'] and t.conditional_origins['Iron Bundle']['item']=='choicespecs'
    t.feed('|replace|p2a: Zoroark|Zoroark|50/100');assert t.conditional_items_disabled
