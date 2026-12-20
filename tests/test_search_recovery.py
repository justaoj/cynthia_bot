import asyncio
import json
from pathlib import Path
import pytest
from cynthia.client.ladder_main import Client
from cynthia.client.search_recovery import sanitized
from cynthia.client.snow_main_v134 import Client as Parent


def test_sanitizer_drops_authentication_lines_html_and_environment_secret(monkeypatch):
    monkeypatch.setenv('CYNTHIA_PS_PASSWORD', 'synthetic-secret')
    text = '<b>Search unavailable</b>\n/trn name,0,private-assertion\nchallstr|secret\npassword value\ntoken abc\n<script>hidden</script>safe synthetic-secret'
    clean = sanitized(text)
    assert 'Search unavailable' in clean and 'safe' in clean
    assert all(x not in clean for x in ('<', 'private-assertion', 'secret', 'challstr', 'password', 'token', 'hidden', '/trn'))


@pytest.mark.parametrize('location', ['global', 'finished_room', 'win_batch'])
def test_popup_after_win_retries_with_capped_backoff_and_records_count(monkeypatch, tmp_path, location):
    async def scenario():
        obj = object.__new__(Client)
        obj.local=True;obj.mode='ladder';obj.username='unit_bot';obj.completed=0;obj.games=100;obj.rows=[]
        obj.rooms={'battle-x':{'turn':5,'tracker':None,'decision_seconds':[],'seen_requests':set(),'side':'p1'}}
        obj.banks={};obj.pool=None;obj.decision_budget_ms=8000;obj.ready=asyncio.Event();obj.ready.set()
        from cynthia.client.replay_log import ReplayLogs
        obj.replay_logs=ReplayLogs(tmp_path/'replays')
        obj.results=tmp_path/'results.csv';obj.pending_ratings={};obj.deferred_leaves=set();obj.ratings_seen=set()
        obj.policy_name='random';obj.policy=None;obj.checkpoint=None;obj.search_config={};obj.native_target=None;obj.native_identity=None;obj.processes=1;obj.code_version='unit'
        sent=[];waits=[];release=asyncio.Event()
        async def send(self, text):sent.append(text)
        async def sleep(delay):waits.append(delay);await release.wait()
        monkeypatch.setattr(Parent,'send',send);monkeypatch.setattr(asyncio,'sleep',sleep)
        if location != 'win_batch':
            await obj.handle('>battle-x\n|win|unit_bot')
            assert obj.completed==1 and obj.rooms['battle-x']['done']
        for index, delay in enumerate((30,60,120,240,300,300)):
            release.clear()
            prefix = '>battle-x\n' if location != 'global' else ''
            if location == 'win_batch' and index == 0:
                prefix += '|win|unit_bot\n'
            await obj.handle(prefix + '|popup|<b>Ladder temporarily unavailable</b>')
            assert obj.completed==1 and obj.rooms['battle-x']['done']
            task=obj.search_retry_task
            await obj.handle('|error|Search temporarily unavailable')
            assert obj.search_retry_task is task
            release.set();await task
            assert waits[-1]==delay and sent[-1]=='|/search gen9randombattle'
        assert obj.pending_search_retries==6
        # Retry count belongs to the next finished game and is persisted in JSONL.
        obj.rooms['battle-y']={'turn':1,'decision_seconds':[]}
        obj.save('battle-y','tie')
        rows=[json.loads(x) for x in obj.results.with_suffix('.jsonl').read_text().splitlines()]
        assert rows[-1]['search_retries']==6 and obj.pending_search_retries==0
    asyncio.run(scenario())


def test_login_failure_is_fatal_and_battle_choice_error_is_preserved(monkeypatch):
    async def scenario():
        obj=object.__new__(Client);obj.mode='ladder';obj.banks={};obj.local=True;obj.pool=None
        obj.replay_logs=type('Logs',(),{'feed':lambda self,p:None})()
        obj.rooms={'battle-x':{'decision_seconds':[],'tracker':None,'seen_requests':set()}}
        for payload in ('|popup|Login rejected', '|error|Invalid password', '|nametaken|unit|Rejected login'):
            with pytest.raises(RuntimeError):await obj.handle(payload)
        await obj.handle('>battle-x\n|error|[Unavailable choice] Cannot switch')
        assert obj.rooms['battle-x']['choice_retries']==1
        with pytest.raises(RuntimeError):await obj.handle('>battle-x\n|error|Other battle failure')
    asyncio.run(scenario())


def test_retry_does_not_interrupt_an_active_battle(monkeypatch):
    async def scenario():
        obj=object.__new__(Client);obj.mode='ladder';obj.completed=0;obj.games=100
        obj.ready=asyncio.Event();obj.ready.set();obj.rooms={'battle-x':{'side':'p1'}}
        async def sleep(delay):assert delay==30
        async def forbidden(text):raise AssertionError('Search during battle')
        monkeypatch.setattr(asyncio,'sleep',sleep);obj.send=forbidden
        await obj.retry_search(30)
        assert getattr(obj,'pending_search_retries',0)==0
    asyncio.run(scenario())
