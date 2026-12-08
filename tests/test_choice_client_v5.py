import asyncio
import pytest
from cynthia.client.choice_main_v5 import Client
from cynthia.engine.choice_context_v5 import ChoiceTracker,ChoiceBayesFloor


def test_versioned_client_retains_the_protected_account_guard():
    with pytest.raises(ValueError,match='prohibited'):
        Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='choicebayes')


def test_versioned_client_uses_isolated_per_room_choice_context(tmp_path):
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='choicebayes',search_ms=20,worlds=4,results=tmp_path/'results.csv')
    assert isinstance(client.policy,ChoiceBayesFloor)
    for room in ['battle-a','battle-b']:
        asyncio.run(client.handle('>'+room+'\n|player|p1|cynthia_local\n|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Kyurem|Kyurem|100/100\n|-ability|p2a: Kyurem|Pressure\n|move|p2a: Kyurem|Ice Beam|p1a: Eevee'))
        assert isinstance(client.rooms[room]['tracker'],ChoiceTracker)
        assert client.rooms[room]['tracker'].public_mechanics['native_context']['p2:Kyurem']['choice_move']=='icebeam'
    assert client.rooms['battle-a']['tracker'] is not client.rooms['battle-b']['tracker']
