import json
from pathlib import Path
import pytest
from cynthia.client.replay_log import ReplayLogs
from scripts.replay_html import extract


@pytest.mark.parametrize('result,ending',[('win','|win|unit_bot'),('loss','|win|other'),('tie','|tie|')])
def test_all_results_capture_clean_playable_log_private_requests_and_late_rating(tmp_path,result,ending):
    r=ReplayLogs(tmp_path);room='battle-gen9randombattle-42'
    r.feed('>lobby\n|challstr|secret\n|popup|assertion=secret')
    r.feed('>'+room+'\n|player|p1|unit_bot\n|player|p2|other\n|tier|[Gen 9] Random Battle\n|turn|1\n|request|{"rqid":1,"side":{"id":"p1","pokemon":[]}}\n|c|other|CHAT_SECRET\n|error|ERROR_SECRET\n|popup|POPUP_SECRET\n|challstr|AUTH_SECRET\n|raw|<script>UNSAFE_HTML</script>\n|move|p1a: A|Splash|p1a: A\n|request|{"rqid":2}\n'+ending)
    r.finish(room,result)
    r.feed('>'+room+"\n|raw|unit_bot's rating: 1000 &rarr; <strong>1020</strong><br />(+20 for winning)")
    base=tmp_path/result/'gen9randombattle-42'
    assert all(base.with_suffix(ext).exists() for ext in ('.html','.log','.requests.jsonl'))
    log=base.with_suffix('.log').read_text();page=base.with_suffix('.html').read_text()
    for marker in ('CHAT_SECRET','ERROR_SECRET','POPUP_SECRET','AUTH_SECRET','UNSAFE_HTML','|request|','challstr'):
        assert marker not in log and marker not in page
    assert 'rating: 1000' in log and '<strong>1020</strong>' in log
    assert extract(base.with_suffix('.html'))==log.rstrip('\n')
    requests=[json.loads(x) for x in base.with_suffix('.requests.jsonl').read_text().splitlines()]
    assert [x['after_line'] for x in requests]==[4,5]
    assert requests[0]['request']['side']['id']=='p1'
    assert len((tmp_path/'index.jsonl').read_text().splitlines())==1


def test_request_offsets_are_sequential_within_one_payload_and_no_auth_fields(tmp_path):
    r=ReplayLogs(tmp_path);room='battle-gen9randombattle-1'
    r.feed('>'+room+'\n|turn|3\n|request|{"rqid":1,"assertion":"PRIVATE"}\n|move|p1a: A|Splash|p1a: A\n|request|{"rqid":2}')
    assert [x['after_line'] for x in r.requests[room]]==[1,2]
    assert 'PRIVATE' not in json.dumps(r.requests)


def test_local_accept_client_feeds_and_finishes_replays(monkeypatch,tmp_path):
    import asyncio
    from cynthia.client.ladder_main import Client
    from cynthia.client.snow_main_v134 import Client as Parent
    obj=object.__new__(Client);obj.local=True;obj.mode='accept';obj.rooms={'battle-local':{}}
    obj.banks={};obj.pool=None;obj.replay_logs=ReplayLogs(tmp_path)
    async def handle(self,payload):pass
    def save(self,room,result):pass
    monkeypatch.setattr(Parent,'handle',handle);monkeypatch.setattr(Parent,'save',save)
    asyncio.run(obj.handle('>battle-local\n|turn|1\n|tie|'))
    obj.save('battle-local','tie')
    assert (tmp_path/'tie/local.log').read_text()=='|turn|1\n|tie|\n'
