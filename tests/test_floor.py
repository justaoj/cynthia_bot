from types import SimpleNamespace
from poke_engine import monte_carlo_tree_search
from cynthia.engine.time_manager import TimeManager
from cynthia.engine.floor import project_option,FloorPolicy
from cynthia.engine.worlds import sample_world
from cynthia.engine.convert import convert
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker
from cynthia.eval.simulator import Simulator
from cynthia.client.worker import policy_snapshot,restore


def test_timer_and_legal_projection():
    assert TimeManager(100).available(.1)==20
    assert TimeManager(100).available(0)==0
    assert TimeManager(100).available(100)==100
    request={'active':[{'moves':[{'id':'thunderbolt','pp':10}],'canTerastallize':'Electric'}],'side':{'pokemon':[{'active':True,'condition':'100/100'},{'active':False,'condition':'100/100'}]}}
    actions=legal_actions(request);world=SimpleNamespace(own_switches={'raichu':2})
    assert project_option('thunderbolt-tera',world,actions).command=='move 1 terastallize'
    assert project_option('switch raichu',world,actions).command=='switch 2'
    assert project_option('switch fainted',world,actions) is None


def test_last_move_is_zero_based_index_for_encore():
    from cynthia.engine.worlds import blank
    left=blank();left.update(id='pikachu',hp=100,maxhp=100,moves=[{'id':'tackle'},{'id':'splash'}],volatiles={'encore':{}})
    right=blank();right.update(id='squirtle',hp=100,maxhp=100,moves=[{'id':'tackle'}])
    frame={'sides':[{'pokemon':[left],'active_index':0,'last_move':'splash'},{'pokemon':[right],'active_index':0}]}
    result=monte_carlo_tree_search(convert(frame),duration_ms=1,threads=1)
    assert {x.move_choice for x in result.side_one}=={'splash','splash-tera'}


def test_sampled_world_uses_private_own_stats_and_preserves_public_faints():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[1,2,3,4],p1={'seed':[1,2,3,5]},p2={'seed':[1,2,3,6]})
        view=state['views'][0];request=view['request'];tracker=Tracker('p1')
        tracker.feed(view['log']);tracker.update_request(request)
        foe=tracker.sides['p2'];active=foe.active;mon=foe.pokemon[active]
        world=sample_world(tracker,request,7)
        own=world.frame['sides'][0]
        for i,p in enumerate(request['side']['pokemon']):
            assert own['pokemon'][i]['stats']==p['stats']
        assert sum(p['hp']>0 for p in world.frame['sides'][1]['pokemon'])==6
        tracker.feed('|faint|p2a: '+active)
        world=sample_world(tracker,request,8)
        assert world.frame['sides'][1]['pokemon'][world.frame['sides'][1]['active_index']]['hp']==0
        tracker.turn_moves=['p2','p1'];tracker.remaining_seconds=23
        restored=restore(policy_snapshot(tracker))
        assert restored.turn_moves==['p2','p1'] and restored.remaining_seconds==23


def test_floor_full_public_decision_is_legal():
    policy=FloorPolicy(30,2,seed=9)
    with Simulator() as sim:
        state=sim.call(op='init',seed=[9,2,3,4],p1={'seed':[9,2,3,5]},p2={'seed':[9,2,3,6]})
        view=state['views'][0];tracker=Tracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
        action=policy.choose(tracker,view['request'])
        assert action in legal_actions(view['request'])
        assert policy.last_diagnostics['world_errors']==[]
        assert policy.last_diagnostics['worlds_completed']>=1


def test_cosmetic_forms_have_identical_stats_and_prior_species():
    from cynthia.engine.worlds import canonical,stats_for
    assert canonical('Sawsbuck-Autumn')=='sawsbuck'
    assert canonical('Florges-Blue')=='florges'
    assert canonical('Alcremie-Salted-Cream')=='alcremie'
    assert stats_for({'species':'Sawsbuck-Autumn','level':80})==stats_for({'species':'Sawsbuck','level':80})


def test_pivot_knockout_correction_retains_switch_options():
    from cynthia.engine.worlds import blank
    from cynthia.engine.corrected import normalize_pivot
    own=blank();own.update(id='pikachu',hp=100,maxhp=100,moves=[{'id':'uturn'}])
    bench=blank();bench.update(id='raichu',hp=100,maxhp=100,moves=[{'id':'tackle'}])
    foe=blank();foe.update(id='squirtle',hp=0,maxhp=100,moves=[{'id':'tackle'}])
    foe_bench=blank();foe_bench.update(id='wartortle',hp=100,maxhp=100,moves=[{'id':'tackle'}])
    frame={'sides':[{'pokemon':[own,bench],'active_index':0,'force_switch':True,'slow_uturn_move':True,'last_move':'uturn'},{'pokemon':[foe,foe_bench],'active_index':0,'force_switch':True}]}
    result=monte_carlo_tree_search(convert(normalize_pivot(frame)),duration_ms=1,threads=1)
    assert [x.move_choice for x in result.side_one]==['switch raichu']
