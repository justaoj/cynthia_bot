from cynthia.battle.tracker import Tracker


def caller():
    t=Tracker('p2');t.feed('|switch|p1a: Giratina|Giratina, L80|100/100\n|-ability|p1a: Giratina|Pressure\n|switch|p2a: Regice|Regice, L88|100/100 slp')
    t.mon('p2a: Regice').moves={'sleeptalk':{'pp':15},'thunderbolt':{'pp':16},'rest':{'pp':8}}
    return t


def test_pressure_cost_for_a_called_attack_is_paid_by_sleep_talk():
    t=caller();t.feed('|move|p2a: Regice|Sleep Talk|p2a: Regice\n|move|p2a: Regice|Thunderbolt|p1a: Giratina|[from] move: Sleep Talk')
    assert t.mon('p2a: Regice').moves['sleeptalk']['pp']==13
    assert t.mon('p2a: Regice').moves['thunderbolt']['pp']==16


def test_sleep_talk_calling_a_self_target_does_not_pay_pressure():
    t=caller();t.feed('|move|p2a: Regice|Sleep Talk|p2a: Regice\n|move|p2a: Regice|Rest|p2a: Regice|[from] move: Sleep Talk')
    assert t.mon('p2a: Regice').moves['sleeptalk']['pp']==14
    assert t.mon('p2a: Regice').moves['rest']['pp']==8
