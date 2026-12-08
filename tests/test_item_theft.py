import pytest
from cynthia.battle.tracker import Tracker

@pytest.mark.parametrize('source',['ability: Magician','ability: Pickpocket','move: Thief','move: Covet','move: Bestow'])
def test_public_item_transfer_clears_the_named_source_holder(source):
    t=Tracker('p1');t.feed('|switch|p1a: Hoopa|Hoopa-Unbound, L80|100/100\n|switch|p2a: Lugia|Lugia, L73|100/100\n|-item|p2a: Lugia|Choice Band')
    t.feed(f'|-item|p1a: Hoopa|Choice Band|[from] {source}|[of] p2a: Lugia')
    assert t.mon('p1a: Hoopa').item=='choiceband'
    assert t.mon('p2a: Lugia').item==''
    if source.startswith('ability:'):assert t.mon('p1a: Hoopa').ability==source.split(': ')[1].lower()
