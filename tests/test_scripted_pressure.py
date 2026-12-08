import pytest
from cynthia.battle.tracker import Tracker


@pytest.mark.parametrize('move,name,maximum',[('mirrorcoat','Mirror Coat',32),('counter','Counter',32),('metalburst','Metal Burst',16),('comeuppance','Comeuppance',16)])
@pytest.mark.parametrize('target',['p2a: Giratina',''])
def test_scripted_retaliation_moves_pay_pressure_even_without_a_logged_target(move,name,maximum,target):
    t=Tracker('p1');t.feed('|switch|p1a: Araquanid|Araquanid, L82|246/246\n|switch|p2a: Giratina|Giratina, L75|100/100\n|-ability|p2a: Giratina|Pressure')
    t.mon('p1a: Araquanid').moves={move:{'pp':maximum}}
    t.feed(f'|move|p1a: Araquanid|{name}|{target}|[still]\n|-fail|p1a: Araquanid')
    assert t.mon('p1a: Araquanid').moves[move]['pp']==maximum-2


def test_retaliation_without_pressure_pays_only_one_pp():
    t=Tracker('p1');t.feed('|switch|p1a: Araquanid|Araquanid, L82|246/246\n|switch|p2a: Giratina|Giratina, L75|100/100\n|move|p1a: Araquanid|Mirror Coat||[still]')
    assert t.mon('p1a: Araquanid').moves['mirrorcoat']['pp']==31
