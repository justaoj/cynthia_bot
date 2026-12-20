import asyncio
from types import SimpleNamespace
import pytest
from scripts.stable_ladder_client import StableClient,sanitized,login_failure
from scripts.ladder_trace_worker import summarize

def test_recoverable_server_text_removes_html_credentials_and_protocol_secrets(monkeypatch):
 monkeypatch.setenv('CYNTHIA_PS_PASSWORD','test-secret')
 text='<b>Search unavailable</b> token=abc assertion="def" challstr=ghi password=test-secret <script>bad()</script>'
 output=sanitized(text)
 assert 'Search unavailable' in output and all(x not in output for x in ('<b>','<script>','bad()','test-secret','abc','def','ghi'))
 assert login_failure('Your login assertion expired') and not login_failure('The ladder is temporarily unavailable')

def test_global_search_error_schedules_one_retry_without_blocking_battle_handling(monkeypatch):
 from cynthia.client.ladder_main import Client as Parent
 async def scenario():
  obj=object.__new__(StableClient);obj.retry_task=None;obj.rooms={};obj.completed=0;obj.games=100;obj.ready=asyncio.Event();obj.ready.set();events=[];handled=[];sent=[];waits=[];release=asyncio.Event();obj.event=events.append
  async def parent(self,payload):handled.append(payload)
  async def sleep(seconds):waits.append(seconds);await release.wait()
  async def send(text):sent.append(text)
  monkeypatch.setattr(Parent,'handle',parent);monkeypatch.setattr(asyncio,'sleep',sleep);obj.send=send
  await obj.handle('|popup|<b>Search temporarily unavailable</b>');task=obj.retry_task
  await obj.handle('|error|Search temporarily unavailable')
  assert obj.retry_task is task and len(events)==2 and sent==[]
  await obj.handle('>battle-x\n|turn|4')
  release.set();await task
  assert waits==[30] and sent==['|/search gen9randombattle'] and handled[-1]=='>battle-x\n|turn|4'
 asyncio.run(scenario())

def test_login_failures_exit_and_battle_errors_are_not_swallowed(monkeypatch):
 from cynthia.client.ladder_main import Client as Parent
 async def scenario():
  obj=object.__new__(StableClient);obj.retry_task=None
  async def forbidden(*args):raise AssertionError('Battle error remains with original handler')
  monkeypatch.setattr(Parent,'handle',forbidden)
  with pytest.raises(RuntimeError,match='login'):await obj.handle('|popup|Incorrect password')
  assert obj.retry_task is None
  with pytest.raises(AssertionError):await obj.handle('>battle-x\n|error|Invalid choice')
 asyncio.run(scenario())

def test_retry_never_starts_a_second_search_during_an_active_battle(monkeypatch):
 async def scenario():
  obj=object.__new__(StableClient);obj.rooms={'battle-x':{'side':'p1','done':False}};obj.completed=0;obj.games=100;obj.ready=asyncio.Event();obj.ready.set()
  async def sleep(seconds):assert seconds==30
  async def forbidden(text):raise AssertionError('Cannot search while playing')
  monkeypatch.setattr(asyncio,'sleep',sleep);obj.send=forbidden
  await obj.retry_search()
 asyncio.run(scenario())

def test_native_mean_values_and_opponent_distribution_are_measured_and_normalized():
 calls=[{'duration_ms':10,'mapping':{'tackle':'move 1','protect':'move 2'},'one':[{'option':'tackle','visits':6,'score':4.2},{'option':'protect','visits':4,'score':1.2}],'two':[{'option':'psychic','visits':7,'score':1.},{'option':'calmmind','visits':3,'score':2.}]}]
 d=summarize({'shares':{'move 1':.6,'move 2':.4},'ladder_phase_native_ms':[10]},calls,'move 1')
 assert d['top_actions'][0]['mean_value']==pytest.approx(.7)
 assert d['predicted_opponent_action_distribution']==pytest.approx({'psychic':.7,'calmmind':.3})
 assert not d['explicit_learned_opponent_model']
