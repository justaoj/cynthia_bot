from collections import Counter
from cynthia.client.ladder_main import prioritize_private_clock,Client
from cynthia.client.snow_main_v134 import Client as Parent

def test_clock_is_processed_before_request_without_changing_battle_events():
 payload='>battle-test\n|turn|7\n|request|{}\n|inactive|Time left: 150 sec this turn | 143 sec total\n|-damage|p1a: X|10/100'
 output=prioritize_private_clock(payload)
 assert Counter(payload.splitlines())==Counter(output.splitlines())
 assert output.index('|inactive|')<output.index('|request|')
 assert output.index('|turn|')<output.index('|-damage|')

def test_local_ladder_client_keeps_corrected_tracker_and_comparison_is_unchanged(monkeypatch):
 def init(self,**kwargs):
  self.local=True;self.search_config={'budget_ms':kwargs['search_ms'],'worlds':kwargs['worlds'],'adaptive':kwargs['adaptive'],'choice':kwargs['choice']};self.policy_name=kwargs['policy']
 monkeypatch.setattr(Parent,'__init__',init)
 p=Client(uri='ws://127.0.0.1:8000/showdown/websocket',username='cynthia_time')
 assert p.policy_name=='supported' and p.search_config['budget_ms']==8000 and p.search_config['time_control']=='ladder8s8percent'

def test_client_import_does_not_preload_an_unselected_native_package():
 import os,subprocess,sys
 from pathlib import Path
 root=Path(__file__).resolve().parents[1]
 env={**os.environ,'PYTHONPATH':str(root)}
 r=subprocess.run([sys.executable,'-c',"import sys;import cynthia.client.ladder_main;assert 'poke_engine' not in sys.modules"],cwd=root,env=env,capture_output=True,text=True)
 assert r.returncode==0,r.stderr


def test_canonical_ladder_routes_only_after_timer_approval(monkeypatch):
 import cynthia.client.main as m
 import cynthia.eval.gate as gate
 import cynthia.client.ladder_main as ladder
 monkeypatch.setattr(gate,'approved',lambda:False)
 import pytest
 with pytest.raises(RuntimeError,match='50-game'):m.Client(uri='ws://127.0.0.1:8000/showdown/websocket',username='cynthia_local',mode='ladder')
 sentinel=object();seen={}
 monkeypatch.setattr(gate,'approved',lambda:True)
 def factory(**kwargs):seen.update(kwargs);return sentinel
 monkeypatch.setattr(ladder,'Client',factory)
 assert m.Client(uri='ws://127.0.0.1:8000/showdown/websocket',username='cynthia_local',mode='ladder') is sentinel
 assert seen['policy']=='floor' and seen['worlds']==4

def test_public_rating_is_numeric_own_account_only_and_deferred_leave_is_released(monkeypatch):
 import asyncio
 from cynthia.engine.ladder_clock import TimerBank
 obj=object.__new__(Client);obj.mode='ladder';obj.local=False;obj.username='bot_account';obj.rooms={'battle-x':{'decision_seconds':[]}};obj.banks={};obj.pending_ratings={'battle-x':0};obj.deferred_leaves={'battle-x'};obj.ratings_seen=set();events=[];sent=[]
 from cynthia.client.replay_log import ReplayLogs
 import tempfile
 replay_dir=tempfile.TemporaryDirectory();obj.replay_logs=ReplayLogs(replay_dir.name)
 obj.rating_event=events.append
 async def handle(self,payload):pass
 async def send(self,text):sent.append(text)
 monkeypatch.setattr(Parent,'handle',handle);monkeypatch.setattr(Parent,'send',send)
 asyncio.run(obj.handle(">battle-x\n|raw|other's rating: 1100 &rarr; <strong>1110</strong>\n|raw|bot_account&#x27;s rating: 1200 &rarr; <strong>1220</strong><br />(+20 for winning)"))
 assert obj.rooms['battle-x']['rating_after']==1220 and len(events)==1 and events[0]['rating_before']==1200
 assert not obj.pending_ratings and sent==['battle-x|/leave']

def test_executor_injects_deadline_into_worker_snapshot_without_mutating_source(monkeypatch):
 from concurrent.futures import ProcessPoolExecutor
 from cynthia.client.ladder_executor import LadderExecutor
 from cynthia.client.worker import choose_result,ready
 calls=[]
 def submit(self,fn,*args,**kwargs):calls.append((fn,args));return 'future'
 monkeypatch.setattr(ProcessPoolExecutor,'submit',submit)
 executor=object.__new__(LadderExecutor);executor.decision_deadline_monotonic=123.5;source={'own':'p1'};request={'rqid':3}
 assert executor.submit(choose_result,source,request)=='future'
 assert calls[0][1][0]=={'own':'p1','policy_deadline_monotonic':123.5} and source=={'own':'p1'}
 executor.submit(ready)
 assert calls[1][1]==()
