from cynthia.battle.tracker import Tracker


def observer():
    t=Tracker('p2')
    t.feed('|switch|p1a: Suicune|Suicune, L82|100/100\n|-ability|p1a: Suicune|Pressure\n|switch|p1a: Eevee|Eevee, L90|100/100\n|switch|p1a: Suicune|Suicune, L82|100/100\n|switch|p2a: Jumpluff|Jumpluff, L87|100/100')
    t.update_request({'active':[{'moves':[{'id':'acrobatics','pp':5,'maxpp':24}]}], 'side':{'pokemon':[{'ident':'p2: Jumpluff','details':'Jumpluff, L87','condition':'100/100','active':True,'moves':['acrobatics']}]}})
    return t


def test_historical_pressure_is_not_charged_against_an_unconfirmed_disguise():
    t=observer()
    t.feed('|move|p2a: Jumpluff|Acrobatics|p1a: Suicune\n|replace|p1a: Zoroark|Zoroark, L83|50/100')
    assert t.sides['p2'].pokemon['Jumpluff'].moves['acrobatics']['pp']==4


def test_current_pressure_announcement_still_charges_two_pp():
    t=observer();t.feed('|-ability|p1a: Suicune|Pressure\n|move|p2a: Jumpluff|Acrobatics|p1a: Suicune')
    assert t.sides['p2'].pokemon['Jumpluff'].moves['acrobatics']['pp']==3
