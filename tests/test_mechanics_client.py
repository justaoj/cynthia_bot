import asyncio
from cynthia.client.main import Client
from cynthia.engine.mechanics import MechanicsFloor,MechanicsTracker
from cynthia.client import worker


def test_mechanics_client_initializes_public_memory_for_each_room(tmp_path):
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='mechanics',search_ms=10,worlds=1,results=tmp_path/'results.csv')
    assert isinstance(client.policy,MechanicsFloor)
    for room in ['battle-one','battle-two']:
        asyncio.run(client.handle('>'+room+'\n|player|p1|cynthia_local\n|switch|p1a: Eevee|Eevee|100/160\n|turn|1\n|move|p1a: Eevee|Wish|p1a: Eevee'))
        assert isinstance(client.rooms[room]['tracker'],MechanicsTracker)
        assert client.rooms[room]['tracker'].public_mechanics['wish']['p1']['due']==3
    assert client.rooms['battle-one']['tracker'] is not client.rooms['battle-two']['tracker']


def test_worker_instantiates_corrected_policy_with_same_config(monkeypatch):
    monkeypatch.setattr(worker,'_POLICY',None)
    worker.initialize('mechanics',4,search_config={'budget_ms':100,'worlds':1})
    assert isinstance(worker._POLICY,MechanicsFloor) and worker._POLICY.worlds==1


def test_pinned_policy_resets_speed_memory_between_battles():
    from types import SimpleNamespace
    from cynthia.client.pinned_initializer import PinnedPolicy
    from cynthia.engine.speed_evidence import SpeedMemory
    class Policy:
        def __init__(self):self.speed_memory=SpeedMemory();self.turn_moves=[];self.last_diagnostics={};self.seen=[]
        def choose(self,tracker,request):self.seen.append(dict(self.speed_memory.history));return 'action'
    base=Policy();wrapped=PinnedPolicy(base,{'binary_sha256':'fixture'})
    wrapped.choose(SimpleNamespace(policy_episode='first',policy_public_delta='',own='p1'),{})
    base.speed_memory.history={'pikachu':[{'fixture':True}]}
    wrapped.choose(SimpleNamespace(policy_episode='first',policy_public_delta='',own='p1'),{})
    wrapped.choose(SimpleNamespace(policy_episode='second',policy_public_delta='',own='p1'),{})
    assert base.seen==[{}, {'pikachu':[{'fixture':True}]}, {}]


def test_pinned_policy_resets_both_evidence_memories_only_for_new_room():
    from types import SimpleNamespace
    from cynthia.client.pinned_initializer import PinnedPolicy
    from cynthia.engine.bayes_evidence import BayesFloor
    base=BayesFloor(10,1);base.choose=lambda tracker,request: 'action'
    wrapped=PinnedPolicy(base,{'binary_sha256':'fixture'})
    tracker=SimpleNamespace(policy_episode='one',policy_public_delta='',own='p1')
    wrapped.choose(tracker,{})
    base.item_memory.history={'greattusk':[{'item':'boosterenergy'}]};base.speed_memory.history={'pikachu':[{'fixture':True}]}
    wrapped.choose(tracker,{})
    assert base.item_memory.history and base.speed_memory.history
    tracker.policy_episode='two';wrapped.choose(tracker,{})
    assert not base.item_memory.history and not base.speed_memory.history


def test_context_client_keeps_per_room_lifecycle_state(tmp_path):
    from cynthia.engine.context_v4 import ContextTracker
    client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',policy='contextbayes',search_ms=10,worlds=1,results=tmp_path/'results.csv')
    asyncio.run(client.handle('>battle-context\n|player|p1|cynthia_local\n|switch|p1a: Hawlucha|Hawlucha|100/100\n|-enditem|p1a: Hawlucha|White Herb'))
    assert isinstance(client.rooms['battle-context']['tracker'],ContextTracker)
    assert client.rooms['battle-context']['tracker'].public_mechanics['native_context']['p1:Hawlucha']['item_lost_this_entry']
