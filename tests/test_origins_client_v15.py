import asyncio
import pytest
from cynthia.client.origins_main_v15 import Client
from cynthia.engine.conditional_origins_v15 import ConditionalOriginTracker,ConditionalOriginFloor


def test_conditional_client_keeps_the_protected_account_guard():
    with pytest.raises(ValueError,match='prohibited'):Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='conditionalorigin')


def test_conditional_client_keeps_item_hypotheses_separate_per_room(tmp_path):
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='conditionalorigin',search_ms=20,worlds=4,results=tmp_path/'results.csv')
    assert isinstance(client.policy,ConditionalOriginFloor)
    for room in ['battle-a','battle-b']:
        asyncio.run(client.handle('>'+room+'\n|player|p1|cynthia_local\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Iron Bundle|Iron Bundle|100/100\n|-enditem|p2a: Iron Bundle|Choice Specs\n|switch|p2a: Blissey|Blissey|100/100\n|switch|p2a: Iron Bundle|Iron Bundle|100/100'))
        t=client.rooms[room]['tracker'];assert isinstance(t,ConditionalOriginTracker)
        assert t.conditional_origins['Iron Bundle']['item']=='choicespecs' and t.conditional_items()['Iron Bundle']['item']=='' and t.sides['p2'].pokemon['Iron Bundle'].item is None
    assert client.rooms['battle-a']['tracker'].no_illusion is not client.rooms['battle-b']['tracker'].no_illusion
