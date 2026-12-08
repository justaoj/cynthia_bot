import pytest
from cynthia.battle.tracker import Tracker


@pytest.mark.parametrize(('suffix','status'),[('y','slp'),('g','brn'),('r','par')])
def test_colored_switch_health_preserves_public_status(suffix,status):
    t=Tracker('p1');t.feed(f'|switch|p2a: Kilowattrel|Kilowattrel, L83|50/100{suffix} {status}')
    mon=t.sides['p2'].pokemon['Kilowattrel']
    assert (mon.hp,mon.maxhp,mon.status)==(50,100,status)
