from cynthia.battle.tracker import Tracker
from cynthia.eval.policies import Policy


def test_maxdamage_can_choose_a_revival_target_with_zero_fainted_health():
    request={'forceSwitch':[True],'side':{'pokemon':[
        {'ident':'p1: Pawmot','details':'Pawmot','condition':'100/100','active':True,'reviving':True},
        {'ident':'p1: Eevee','details':'Eevee','condition':'0 fnt','active':False},
    ]}}
    assert Policy('maxdamage').choose(Tracker('p1'),request).command=='switch 2'
