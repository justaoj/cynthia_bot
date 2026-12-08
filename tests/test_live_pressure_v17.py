from cynthia.battle.tracker import Tracker
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.engine.conditional_moves_v16 import ConditionalMovesTracker
from cynthia.eval.simulator import Simulator


def test_actual_recoil_ko_removes_pressure_before_a_queued_no_target_attack():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','level':100,'evs':{'hp':252,'def':0},'moves':['seismictoss','leechlife'],'ability':'Natural Cure'}]},p2={'team':[{'species':'Corviknight','level':100,'moves':['substitute','bravebird'],'ability':'Pressure'},{'species':'Mew','moves':['splash'],'ability':'Synchronize'}]})
        for _ in range(3):
            state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
        state=sim.call(op='choose',side='p1',choice='move 2');state=sim.call(op='choose',side='p2',choice='move 2')
        view=state['views'][1];assert '|[notarget]' in view['log'] and '|faint|p2a: Corviknight' in view['log']
        after=LivePressureMovesTracker('p2');before=ConditionalMovesTracker('p2');plain=Tracker('p2')
        for t in (after,before,plain):t.feed(view['log']);t.update_request(view['request'])
        expected=next(m['pp'] for m in sim.call(op='frame')['sides'][0]['pokemon'][0]['moves'] if m['id']=='leechlife')
        assert before.no_illusion.sides['p1'].pokemon['Blissey'].moves['leechlife']['pp']==expected-1
        assert after.no_illusion.sides['p1'].pokemon['Blissey'].moves['leechlife']['pp']==expected
        snapshot=after.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()


def test_living_pressure_still_charges_extra_and_start_preserves_shadow_type():
    t=LivePressureMovesTracker('p2');t.feed('|start\n|switch|p1a: Lurantis|Lurantis|100/100\n|switch|p2a: Corviknight|Corviknight|100/100\n|-ability|p2a: Corviknight|Pressure\n|move|p1a: Lurantis|Leech Life|p2a: Corviknight')
    assert t.no_illusion.sides['p1'].pokemon['Lurantis'].moves['leechlife']['pp']==14
