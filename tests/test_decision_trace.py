import asyncio
import json
from types import SimpleNamespace
import pytest
from cynthia.client.decision_trace import details,merge_phases,append


def sample():
    return {'shares':{'move 1':.6,'move 2':.4},'root_action_totals':{'move 1':{'visits':6,'total_score':4.2},'move 2':{'visits':4,'total_score':1.2}},'opponent_root_distribution':{'psychic':.7,'calmmind':.3},'native_ms_requested':10,'sampled_worlds':[{'seed':1}],'worlds_completed':1}


def test_measured_values_opponent_policy_and_same_world_phase_deduplication():
    first=sample();second=sample();second['native_ms_requested']=30
    merged={**first,**merge_phases([first,second])};d=details(merged,'move 2')
    assert d['chosen_action']=='move 2' and d['top_actions'][0]['mean_value']==pytest.approx(.7)
    assert d['top_actions'][0]['native_visits']==12 and d['worlds_sampled']==1
    assert d['predicted_opponent_action_distribution'][0]=={'action':'psychic','probability':.7}
    assert not d['explicit_learned_opponent_model']
    assert details({},'switch 2')['top_actions']==[]


def test_single_row_serialization_and_file_write_cost_below_5ms(tmp_path):
    d=sample();d['sampled_worlds']=[{'seed':i,'opponent_team':[{'id':'fixture','moves':['a','b','c','d'],'ability':'pressure','item':'leftovers'} for _ in range(6)]} for i in range(4)]
    costs=[append(tmp_path/'trace.jsonl','battle-fixture',5,i,'move 1',d) for i in range(100)]
    assert max(costs)<5
    rows=[json.loads(x) for x in (tmp_path/'trace.jsonl').read_text().splitlines()]
    assert len(rows)==100 and rows[-1]['turn']==5 and rows[-1]['worlds_sampled']==4


def test_actual_action_is_sent_before_diagnostic_io(monkeypatch,tmp_path):
    from cynthia.client.ladder_main import Client
    from cynthia.client.snow_main_v134 import Client as Parent
    from cynthia.client import decision_trace
    async def scenario():
        obj=object.__new__(Client);obj.results=tmp_path/'out.csv';obj.rooms={'battle-x':{'turn':3,'request':{'rqid':2},'decision_diagnostics':sample()}}
        events=[]
        async def send(self,text):events.append(('sent',text))
        def record(*args):events.append(('trace',args[4]));return .1
        monkeypatch.setattr(Parent,'send',send);monkeypatch.setattr(decision_trace,'append',record)
        await obj.send('battle-x|/choose switch 2|2')
        assert events==[('sent','battle-x|/choose switch 2|2'),('trace','switch 2')]
    asyncio.run(scenario())
