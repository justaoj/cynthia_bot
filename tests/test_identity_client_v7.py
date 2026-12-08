import asyncio
import pytest
from cynthia.client.identity_main_v7 import Client
from cynthia.engine.identity_history_v7 import IdentityTracker,IdentityBayesFloor


def test_versioned_client_retains_the_protected_account_guard():
    with pytest.raises(ValueError,match='prohibited'):
        Client('ws://127.0.0.1:8000/showdown/websocket','protected_account',policy='identity')


def test_versioned_client_uses_isolated_per_room_identity_context(tmp_path):
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='identity',search_ms=20,worlds=4,results=tmp_path/'results.csv')
    assert isinstance(client.policy,IdentityBayesFloor)
    for room in ['battle-a','battle-b']:
        asyncio.run(client.handle('>'+room+'\n|player|p1|cynthia_local\n|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Kyurem|Kyurem|100/100\n|-ability|p2a: Kyurem|Pressure\n|move|p2a: Kyurem|Ice Beam|p1a: Eevee'))
        assert isinstance(client.rooms[room]['tracker'],IdentityTracker)
        assert client.rooms[room]['tracker'].inference.appearance_confirmed['p2']
        assert client.rooms[room]['tracker'].public_mechanics['native_context']['p2:Kyurem']['choice_move']=='icebeam'
    assert client.rooms['battle-a']['tracker'] is not client.rooms['battle-b']['tracker']
