import asyncio
import pytest
from cynthia.client.conditional_main_v14 import Client
from cynthia.engine.conditional_items_v14 import ConditionalItemTracker,ConditionalItemFloor


def test_conditional_client_keeps_the_protected_account_guard():
    with pytest.raises(ValueError,match='prohibited'):Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='conditionalitem')


def test_conditional_client_keeps_item_hypotheses_separate_per_room(tmp_path):
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='conditionalitem',search_ms=20,worlds=4,results=tmp_path/'results.csv')
    assert isinstance(client.policy,ConditionalItemFloor)
    for room in ['battle-a','battle-b']:
        asyncio.run(client.handle('>'+room+'\n|player|p1|cynthia_local\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Iron Bundle|Iron Bundle|100/100\n|-enditem|p2a: Iron Bundle|Choice Specs\n|switch|p2a: Blissey|Blissey|100/100\n|switch|p2a: Iron Bundle|Iron Bundle|100/100'))
        t=client.rooms[room]['tracker'];assert isinstance(t,ConditionalItemTracker)
        assert t.conditional_items()['Iron Bundle']['item']=='' and t.sides['p2'].pokemon['Iron Bundle'].item is None
    assert client.rooms['battle-a']['tracker'].no_illusion is not client.rooms['battle-b']['tracker'].no_illusion
