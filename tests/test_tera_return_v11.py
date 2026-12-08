from cynthia.engine.tera_return_v11 import TeraReturnTracker,TeraReturnFloor,detail_tera,correct_public_tera
from cynthia.engine.bench_recovery_v9 import RecoveryTracker,RecoveryBayesFloor
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.engine.worlds import World
from cynthia.eval.simulator import Simulator
import pytest


def test_actual_tera_return_does_not_terastallize_an_unrelated_active():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[99,22,33,44],p1={'team':[{'species':'Regirock','level':83,'ability':'Clear Body','teraType':'Fighting','moves':['rest']},{'species':'Chien-Pao','level':72,'ability':'Sword of Ruin','moves':['sacredsword']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['splash']}]})
        for choice in ['move 1 terastallize','switch 2','switch 2','switch 2']:
            state=sim.call(op='choose',side='p1',choice=choice);state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][1];new=TeraReturnTracker('p2');old=RecoveryTracker('p2');plain=Tracker('p2')
        for t in (new,old,plain):t.feed(view['log']);t.update_request(view['request'])
        snapshot=new.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()
        old_world=RecoveryBayesFloor(20,1,seed=0).build_world(old,view['request'],0);new_world=TeraReturnFloor(20,1,seed=0).build_world(new,view['request'],0)
        old_side=old_world.frame['sides'][1];side=new_world.frame['sides'][1]
        assert old_side['pokemon'][old_side['active_index']]['terastallized']
        assert side['pokemon'][side['active_index']]['id']=='chienpao' and not side['pokemon'][side['active_index']]['terastallized']
        regirock=next(p for p in side['pokemon'] if p['id']=='regirock');assert regirock['terastallized'] and regirock['tera_type']=='Fighting'
        assert new.public_mechanics['tera_detail_restorations']==1
        assert not new.identity_notes  # Tera return details never prove an identity.
        other=TeraReturnFloor(20,1,seed=0).build_world(restore(policy_snapshot(new)),view['request'],0)
        assert other.frame==new_world.frame


def test_public_details_and_spent_marker_never_change_an_active_body():
    assert detail_tera('Regirock, L83, tera:Fighting')=='Fighting'
    assert not detail_tera('Regirock, L83')
    t=TeraReturnTracker('p1');t.feed('|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Regirock|Regirock|100/100\n|-terastallize|p2a: Regirock|Fighting\n|switch|p2a: Chien-Pao|Chien-Pao|100/100')
    world=World({'sides':[{'active_index':0,'pokemon':[{'id':'eevee','hp':10}]},{'active_index':0,'pokemon':[{'id':'chienpao','hp':10,'terastallized':True}]}]},0,{})
    with pytest.raises(ValueError,match='refusing phantom'):correct_public_tera(world,t)


def test_public_replacement_keeps_the_current_body_tera_without_reconfirming():
    t=TeraReturnTracker('p1');t.feed('|switch|p2a: Dragapult|Dragapult|100/100\n|-terastallize|p2a: Dragapult|Dark\n|replace|p2a: Zoroark|Zoroark-Hisui|60/100\n|switch|p2a: Eevee|Eevee|100/100')
    mon=t.inference.sides['p2'].pokemon['Zoroark']
    assert mon.tera=='Dark' and mon.tera_type=='Dark'
    assert t.public_mechanics['current_tera']['p2']==''


def test_fainted_bookkeeping_marker_preserves_spent_team_without_active_tera():
    t=TeraReturnTracker('p1');t.feed('|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Regirock|Regirock|100/100\n|-terastallize|p2a: Regirock|Fighting\n|faint|p2a: Regirock\n|switch|p2a: Chien-Pao|Chien-Pao|100/100')
    world=World({'sides':[{'active_index':0,'pokemon':[{'id':'eevee','hp':10}]},{'active_index':0,'pokemon':[{'id':'chienpao','hp':10,'terastallized':True},{'id':'regirock','hp':0,'terastallized':False}]}]},0,{})
    correct_public_tera(world,t);side=world.frame['sides'][1]
    assert not side['pokemon'][0]['terastallized'] and side['pokemon'][1]['terastallized']
