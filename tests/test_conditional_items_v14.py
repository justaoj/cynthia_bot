import copy
from cynthia.engine.conditional_items_v14 import ConditionalItemTracker,ConditionalItemFloor,project_current_items
from cynthia.engine.tera_return_v11 import TeraReturnTracker,TeraReturnFloor
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import restore,policy_snapshot
from cynthia.eval.simulator import Simulator


def test_actual_knock_off_on_entry_stays_removed_in_a_no_illusion_world():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','moves':['softboiled'],'ability':'Natural Cure'},{'species':'Iron Bundle','level':78,'moves':['hydropump'],'ability':'Quark Drive','item':'Choice Specs'}]},p2={'team':[{'species':'Mew','moves':['knockoff','splash'],'ability':'Synchronize'}]})
        for own,foe in [('switch 2','move 1'),('switch 2','move 2'),('switch 2','move 2')]:
            state=sim.call(op='choose',side='p1',choice=own);state=sim.call(op='choose',side='p2',choice=foe)
        view=state['views'][1];tracker=ConditionalItemTracker('p2');old=TeraReturnTracker('p2');plain=Tracker('p2')
        for t in (tracker,old,plain):t.feed(view['log']);t.update_request(view['request'])
        snapshot=tracker.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()
        assert tracker.conditional_items()['Iron Bundle']['item']=='' and tracker.sides['p1'].pokemon['Iron Bundle'].item is None
        before_policy=TeraReturnFloor(20,1,seed=0);after_policy=ConditionalItemFloor(20,1,seed=0)
        for seed in range(100):
            before=before_policy.build_world(old,view['request'],seed)
            if not any(c['ability']=='illusion' for c in before.sampled_sets):break
        else:raise AssertionError('No supported no-Illusion fixture')
        after=after_policy.build_world(tracker,view['request'],seed);side=before.frame['sides'][1];original=side['pokemon'][side['active_index']];side=after.frame['sides'][1];fixed=side['pokemon'][side['active_index']]
        assert original['item'] and fixed['item']=='' and fixed['conditional_item_projection']['changed']
        restored=ConditionalItemFloor(20,1,seed=0).build_world(restore(policy_snapshot(tracker)),view['request'],seed);assert restored.frame==after.frame
        illusion=copy.deepcopy(before);illusion.sampled_sets[0]['ability']='illusion';encoded=copy.deepcopy(illusion.frame);project_current_items(illusion,tracker);assert illusion.frame==encoded
        offset=len(view['log']);state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 2');view=state['views'][1]
        for t in (tracker,old):t.feed(view['log'][offset:]);t.update_request(view['request'])
        for seed in range(100):
            before=before_policy.build_world(old,view['request'],seed);side=before.frame['sides'][1];mon=side['pokemon'][side['active_index']]
            if mon['item']=='choicespecs' and not any(c['ability']=='illusion' for c in before.sampled_sets):break
        else:raise AssertionError('No supported Choice-item fixture')
        assert mon.get('choice_lock_projected') and any(m.get('disabled') for m in mon['moves'])
        after=after_policy.build_world(tracker,view['request'],seed);side=after.frame['sides'][1];fixed=side['pokemon'][side['active_index']]
        assert fixed['item']=='' and not fixed.get('choice_lock_projected') and not any(m.get('disabled') for m in fixed['moves'])


def test_public_ability_modification_disables_the_extra_conditional_history():
    t=ConditionalItemTracker('p1');t.feed('|switch|p2a: Iron Bundle|Iron Bundle|100/100\n|-enditem|p2a: Iron Bundle|Choice Specs\n|move|p1a: Mew|Skill Swap|p2a: Iron Bundle')
    assert t.conditional_items_disabled
