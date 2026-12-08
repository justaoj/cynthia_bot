import copy,hashlib,json
from pathlib import Path
from types import SimpleNamespace
import pytest
from cynthia.client.worker import policy_snapshot,restore
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker,correct_ability_effects
from cynthia.eval import ability_gate_v106 as gate

def test_public_ability_effects_survive_actual_worker_snapshot_contract():
 t=AbilityMovesTracker('p1')
 t.feed('|switch|p1a: Houndoom|Houndoom|100/100\n|switch|p2a: Eevee|Eevee|100/100\n|turn|1\n|-start|p1a: Houndoom|ability: Flash Fire')
 r=restore(policy_snapshot(t))
 frame={'sides':[{'active_index':0,'pokemon':[{'name':'Houndoom','ability':'flashfire','volatiles':{}}]},{'active_index':0,'pokemon':[{'name':'Eevee','ability':'runaway','volatiles':{}}]}]}
 a=correct_ability_effects(SimpleNamespace(frame=copy.deepcopy(frame)),t)
 b=correct_ability_effects(SimpleNamespace(frame=copy.deepcopy(frame)),r)
 assert a.frame==b.frame and a.frame['sides'][0]['pokemon'][0]['volatiles']['flashfire']['public_lifecycle']

def test_new_input_gate_rejects_partial_or_modified_evidence(tmp_path,monkeypatch):
 monkeypatch.setattr(gate,'ROOT',tmp_path);monkeypatch.setattr(gate,'supported_gate',lambda:True)
 p=tmp_path/'runs/tracker/ability_effects_gate_v106.json';p.parent.mkdir(parents=True)
 source=tmp_path/'source';source.write_text('fixed source');report=tmp_path/'report';report.write_text('completed report')
 sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
 r={'passed':True,'runtime_tracker':'cynthia.engine.ability_effects_v108.AbilityMovesTracker','battles':31653,'mismatches':0,'source_hashes':{'source':sha(source)},'report_hashes':{'report':sha(report)}}
 p.write_text(json.dumps(r));assert gate.tracker_gate_passes()
 r['battles']=31652;p.write_text(json.dumps(r));assert not gate.tracker_gate_passes()
 r['battles']=31653;p.write_text(json.dumps(r));report.write_text('tampered');assert not gate.tracker_gate_passes()

def test_spawned_initializer_cannot_bypass_new_input_prerequisite(monkeypatch):
 from cynthia.client import pinned_initializer_v106 as init
 monkeypatch.setattr(gate,'tracker_gate_passes',lambda:False)
 with pytest.raises(RuntimeError,match='gate'):init.initialize('supported',0,None,{'budget_ms':500,'worlds':4})
